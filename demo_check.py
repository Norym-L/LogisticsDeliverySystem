# -*- coding: utf-8 -*-
"""检查 demo_seed.py 写入的演示运单。

在仓库根目录、并且已经执行过 python demo_seed.py 之后：

    python demo_check.py

先核对库里的单号、状态、网点、轨迹，再请求本机后端接口。
每一项打印 [通过] 或 [失败]。有失败时进程退出码为 1。
"""

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

DB_HOST = "127.0.0.1"
DB_PORT = "3308"
DB_NAME = "logistics"
DB_USER = "root"
DB_PASSWORD = "123456"
API_BASE = "http://127.0.0.1:18080"

ORDER_NO = "LD20261215A11DEC150001"
SENDER_PHONE = "13700000001"
RECEIVER_PHONE = "13700000002"

# 北京 → 天津 → 济南 → 南京 → 杭州，与种子线路上的最短路一致。
ROUTE = (
    ("1", "ST001", "北京转运中心", "ARRIVED", "1", "1", ""),
    ("2", "ST002", "天津转运中心", "ARRIVED", "1", "1", "T001"),
    ("3", "ST003", "济南转运中心", "PENDING", "0", "0", "T002"),
    ("4", "ST005", "南京转运中心", "PENDING", "0", "0", ""),
    ("5", "ST008", "杭州转运中心", "PENDING", "0", "0", ""),
)


def configure_output():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


def find_mysql():
    for name in ("mysql", "mysql.exe"):
        found = shutil.which(name)
        if found:
            return found
    fallback = r"C:\dev\mysql-8.0.46-winx64\bin\mysql.exe"
    if os.path.isfile(fallback):
        return fallback
    return None


def query(executable, sql):
    env = os.environ.copy()
    env["MYSQL_PWD"] = DB_PASSWORD
    completed = subprocess.run(
        [
            executable,
            "--protocol=TCP",
            "-h" + DB_HOST,
            "-P" + DB_PORT,
            "-u" + DB_USER,
            "--default-character-set=utf8mb4",
            "--connect-timeout=5",
            "-N",
            "-B",
            DB_NAME,
        ],
        input=sql.encode("utf-8"),
        capture_output=True,
        env=env,
        check=False,
    )
    text = (
        completed.stdout.decode("utf-8", "replace")
        + completed.stderr.decode("utf-8", "replace")
    )
    lines = []
    for line in text.splitlines():
        # 只去掉换行。strip() 会吃掉行尾的制表符，空车次会被当成缺列。
        cleaned = line.rstrip("\r\n")
        if not cleaned.strip():
            continue
        if cleaned.startswith("mysql:") or cleaned.lstrip().upper().startswith("WARNING:"):
            continue
        lines.append(cleaned)
    if completed.returncode != 0:
        raise RuntimeError("\n".join(lines) or "mysql 退出码 {0}".format(completed.returncode))
    return lines


class Report(object):
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name, ok, detail=""):
        mark = "通过" if ok else "失败"
        if ok:
            self.passed += 1
        else:
            self.failed += 1
        suffix = "：{0}".format(detail) if detail else ""
        print("[{0}] {1}{2}".format(mark, name, suffix))


def check_database(report, executable):
    order_sql = """
    SELECT o.order_no, o.state, o.goods_desc, o.sender_name, o.sender_phone,
           o.receiver_name, o.receiver_phone, o.price, o.current_seq,
           fs.code, fs.name, ts.code, ts.name, cs.code, cs.name, ap.username
    FROM delivery_order o
    JOIN station fs ON fs.id = o.from_station_id
    JOIN station ts ON ts.id = o.to_station_id
    LEFT JOIN station cs ON cs.id = o.current_station_id
    LEFT JOIN operator ap ON ap.id = o.approve_by
    WHERE o.order_no = '{0}';
    """.format(ORDER_NO)
    rows = query(executable, order_sql)
    if not rows:
        report.check("运单存在", False, "库里没有 {0}，请先运行 python demo_seed.py".format(ORDER_NO))
        return False

    fields = rows[-1].split("\t")
    if len(fields) < 16:
        report.check("运单字段", False, rows[-1])
        return False

    report.check("单号", fields[0] == ORDER_NO, fields[0])
    report.check("状态为运送中 SENDING", fields[1] == "SENDING", fields[1])
    report.check("货物为教材", fields[2] == "教材", fields[2])
    report.check(
        "寄件人",
        fields[3] == "张三" and fields[4] == SENDER_PHONE,
        "{0} {1}".format(fields[3], fields[4]),
    )
    report.check(
        "收件人",
        fields[5] == "李四" and fields[6] == RECEIVER_PHONE,
        "{0} {1}".format(fields[5], fields[6]),
    )
    report.check("最终运费 37.00", fields[7] == "37.00", fields[7])
    report.check("当前进度在第 2 站", fields[8] == "2", "current_seq={0}".format(fields[8]))
    report.check(
        "始发站北京转运中心",
        fields[9] == "ST001" and fields[10] == "北京转运中心",
        "{0} {1}".format(fields[9], fields[10]),
    )
    report.check(
        "目的站杭州转运中心",
        fields[11] == "ST008" and fields[12] == "杭州转运中心",
        "{0} {1}".format(fields[11], fields[12]),
    )
    report.check(
        "当前站天津转运中心",
        fields[13] == "ST002" and fields[14] == "天津转运中心",
        "{0} {1}".format(fields[13], fields[14]),
    )
    report.check("批准人是路径管理员 admin", fields[15] == "admin", fields[15])

    route_sql = """
    SELECT r.seq, s.code, s.name, r.status,
           IF(r.depart_time IS NULL, '0', '1'),
           IF(r.actual_arrive_time IS NULL, '0', '1'),
           IFNULL(r.arrive_trip_no, '')
    FROM order_route r
    JOIN station s ON s.id = r.station_id
    WHERE r.order_id = (SELECT id FROM delivery_order WHERE order_no = '{0}')
    ORDER BY r.seq;
    """.format(ORDER_NO)
    route_rows = [line.split("\t") for line in query(executable, route_sql)]
    expected = [list(item) for item in ROUTE]
    report.check(
        "轨迹共 5 站且顺序、状态、车次与演示数据一致",
        route_rows == expected,
        "实际 {0}".format(" → ".join(row[1] for row in route_rows) if route_rows else "空"),
    )

    gap_sql = """
    SELECT COUNT(*)
    FROM order_route r1
    JOIN order_route r2 ON r2.order_id = r1.order_id AND r2.seq = r1.seq + 1
    LEFT JOIN route_edge e
           ON e.station_a_id = LEAST(r1.station_id, r2.station_id)
          AND e.station_b_id = GREATEST(r1.station_id, r2.station_id)
    WHERE r1.order_id = (SELECT id FROM delivery_order WHERE order_no = '{0}')
      AND e.id IS NULL;
    """.format(ORDER_NO)
    gaps = query(executable, gap_sql)
    report.check("相邻网点在种子线路中连通", gaps == ["0"], "缺边 {0} 段".format(gaps[-1] if gaps else "未知"))
    return True


def fetch_json(path):
    request = urllib.request.Request(API_BASE + path)
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("code") != 0:
        raise RuntimeError(json.dumps(payload, ensure_ascii=False)[:300])
    return payload.get("data")


def check_api(report):
    try:
        detail = fetch_json("/api/user/orders/{0}".format(ORDER_NO))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
        report.check(
            "接口能查到该运单",
            False,
            "请求 {0}/api/user/orders/{1} 失败：{2}".format(API_BASE, ORDER_NO, exc),
        )
        return

    state = detail.get("state") if isinstance(detail, dict) else None
    report.check("接口返回同一单号", isinstance(detail, dict) and detail.get("orderNo") == ORDER_NO, str(detail.get("orderNo") if isinstance(detail, dict) else detail))
    report.check("接口状态为 SENDING", state == "SENDING", str(state))

    trajectory = detail.get("trajectory") if isinstance(detail, dict) else None
    names = []
    if isinstance(trajectory, list):
        names = [str(node.get("stationName")) for node in trajectory if isinstance(node, dict)]
    expected_names = [item[2] for item in ROUTE]
    report.check(
        "接口轨迹网点",
        names == expected_names,
        " → ".join(names) if names else "空",
    )

    position = detail.get("currentPosition") if isinstance(detail, dict) else None
    mode = position.get("mode") if isinstance(position, dict) else None
    from_name = position.get("fromStationName") if isinstance(position, dict) else None
    to_name = position.get("toStationName") if isinstance(position, dict) else None
    report.check(
        "接口当前位置为天津发往济南的在途",
        mode == "IN_TRANSIT" and from_name == "天津转运中心" and to_name == "济南转运中心",
        "{0} {1} → {2}".format(mode, from_name, to_name),
    )

    try:
        listed = fetch_json("/api/user/orders?phone={0}".format(RECEIVER_PHONE))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
        report.check("按收件人手机号能查到该单", False, str(exc))
        return
    numbers = []
    if isinstance(listed, list):
        numbers = [item.get("orderNo") for item in listed if isinstance(item, dict)]
    report.check("按收件人手机号能查到该单", ORDER_NO in numbers, RECEIVER_PHONE)


def main():
    configure_output()
    report = Report()
    executable = find_mysql()
    if not executable:
        report.check("连接 MySQL", False, "找不到 mysql 客户端")
    else:
        try:
            check_database(report, executable)
        except RuntimeError as exc:
            report.check("读取数据库", False, str(exc))
        check_api(report)

    print("合计：通过 {0} 项，失败 {1} 项".format(report.passed, report.failed))
    return 0 if report.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
