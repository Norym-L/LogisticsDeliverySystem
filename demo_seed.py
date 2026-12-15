# -*- coding: utf-8 -*-
"""写入一单课堂演示运单。

在仓库根目录执行：

    python demo_seed.py

使用已经由 sql/seed.sql 写入的驿站、线路和账号，不新建网点、不改口令。
重复执行会先删掉同一单号再写入，其它订单不动。
写完后执行 python demo_check.py 检查。

连接与 sql/README 一致：127.0.0.1:3308，库 logistics，root / 123456。
"""

import os
import shutil
import subprocess
import sys

DB_HOST = "127.0.0.1"
DB_PORT = "3308"
DB_NAME = "logistics"
DB_USER = "root"
DB_PASSWORD = "123456"

# 与 OrderServiceImpl 相同：LD + yyyyMMdd + 12 位十六进制，共 22 字符。
ORDER_NO = "LD20261215A11DEC150001"

SQL = r"""
START TRANSACTION;

DELETE FROM delivery_order WHERE order_no = 'LD20261215A11DEC150001';

INSERT INTO delivery_order (
    order_no, sender_name, sender_phone, receiver_name, receiver_phone,
    from_station_id, to_station_id, goods_desc,
    weight, volume_cm3, quoted_price,
    actual_volume_cm3, actual_weight, price,
    price_confirmed_at, price_confirmed_operator, receipt_confirmed_at,
    state, current_seq, current_station_id,
    approve_deadline, approve_by, approve_time,
    forward_station_count, create_time
)
SELECT
    'LD20261215A11DEC150001',
    '张三', '13700000001', '李四', '13700000002',
    origin.id, dest.id, '教材',
    2.40, 12000.00, 37.00,
    12000.00, 2.40, 37.00,
    DATE_SUB(NOW(), INTERVAL 80 MINUTE),
    station_admin.id,
    DATE_SUB(NOW(), INTERVAL 80 MINUTE),
    'SENDING', 2, current_stop.id,
    DATE_SUB(NOW(), INTERVAL 100 MINUTE),
    path_admin.id,
    DATE_SUB(NOW(), INTERVAL 90 MINUTE),
    5,
    DATE_SUB(NOW(), INTERVAL 120 MINUTE)
FROM station AS origin
JOIN station AS dest ON dest.code = 'ST008'
JOIN station AS current_stop ON current_stop.code = 'ST002'
JOIN operator AS station_admin ON station_admin.username = 'st001'
JOIN operator AS path_admin ON path_admin.username = 'admin'
WHERE origin.code = 'ST001';

SET @demo_order_id = (
    SELECT id FROM delivery_order WHERE order_no = 'LD20261215A11DEC150001'
);

INSERT INTO order_route (
    order_id, seq, station_id, arrive_trip_no, planned_time,
    depart_time, actual_arrive_time, arrive_operator_id, status
)
SELECT @demo_order_id, 1, s.id, NULL,
       DATE_SUB(NOW(), INTERVAL 120 MINUTE),
       DATE_SUB(NOW(), INTERVAL 70 MINUTE),
       DATE_SUB(NOW(), INTERVAL 80 MINUTE),
       op.id, 'ARRIVED'
FROM station AS s
JOIN operator AS op ON op.username = 'st001'
WHERE s.code = 'ST001' AND @demo_order_id IS NOT NULL;

INSERT INTO order_route (
    order_id, seq, station_id, arrive_trip_no, planned_time,
    depart_time, actual_arrive_time, arrive_operator_id, status
)
SELECT @demo_order_id, 2, s.id, 'T001',
       DATE_SUB(NOW(), INTERVAL 40 MINUTE),
       DATE_SUB(NOW(), INTERVAL 10 MINUTE),
       DATE_SUB(NOW(), INTERVAL 40 MINUTE),
       op.id, 'ARRIVED'
FROM station AS s
JOIN operator AS op ON op.username = 'st002'
WHERE s.code = 'ST002' AND @demo_order_id IS NOT NULL;

INSERT INTO order_route (
    order_id, seq, station_id, arrive_trip_no, planned_time, status
)
SELECT @demo_order_id, 3, s.id, 'T002',
       DATE_ADD(NOW(), INTERVAL 1 HOUR), 'PENDING'
FROM station AS s
WHERE s.code = 'ST003' AND @demo_order_id IS NOT NULL;

INSERT INTO order_route (
    order_id, seq, station_id, planned_time, status
)
SELECT @demo_order_id, 4, s.id,
       DATE_ADD(NOW(), INTERVAL 1 DAY), 'PENDING'
FROM station AS s
WHERE s.code = 'ST005' AND @demo_order_id IS NOT NULL;

INSERT INTO order_route (
    order_id, seq, station_id, planned_time, status
)
SELECT @demo_order_id, 5, s.id,
       DATE_ADD(NOW(), INTERVAL 2 DAY), 'PENDING'
FROM station AS s
WHERE s.code = 'ST008' AND @demo_order_id IS NOT NULL;

COMMIT;
""".strip()

CONFIRM_SQL = """
SELECT o.order_no, o.state, fs.code, fs.name, ts.code, ts.name, cs.code, cs.name,
       GROUP_CONCAT(CONCAT(r.seq, ':', st.code) ORDER BY r.seq SEPARATOR ',')
FROM delivery_order o
JOIN station fs ON fs.id = o.from_station_id
JOIN station ts ON ts.id = o.to_station_id
JOIN station cs ON cs.id = o.current_station_id
JOIN order_route r ON r.order_id = o.id
JOIN station st ON st.id = r.station_id
WHERE o.order_no = 'LD20261215A11DEC150001'
GROUP BY o.order_no, o.state, fs.code, fs.name, ts.code, ts.name, cs.code, cs.name;
""".strip()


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


def mysql_args(executable, query=False):
    args = [
        executable,
        "--protocol=TCP",
        "-h" + DB_HOST,
        "-P" + DB_PORT,
        "-u" + DB_USER,
        "--default-character-set=utf8mb4",
        "--connect-timeout=5",
        DB_NAME,
    ]
    if query:
        args[-1:-1] = ["-N", "-B"]
    return args


def run_mysql(executable, sql, query=False):
    env = os.environ.copy()
    env["MYSQL_PWD"] = DB_PASSWORD
    completed = subprocess.run(
        mysql_args(executable, query=query),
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
        cleaned = line.rstrip("\r\n")
        if not cleaned.strip():
            continue
        if cleaned.startswith("mysql:") or cleaned.lstrip().upper().startswith("WARNING:"):
            continue
        lines.append(cleaned)
    return completed.returncode, lines


def main():
    configure_output()
    executable = find_mysql()
    if not executable:
        print("[失败] 找不到 mysql 客户端。请先安装 MySQL 8 客户端，或把它加入 PATH。")
        return 1

    code, lines = run_mysql(executable, SQL)
    if code != 0:
        print("[失败] 写入演示运单失败。")
        for line in lines:
            print(line)
        return 1

    code, lines = run_mysql(executable, CONFIRM_SQL, query=True)
    if code != 0 or not lines:
        print("[失败] 演示运单没有写入。请确认已执行 sql/seed.sql，且 ST001–ST008、admin、st001、st002 都在。")
        for line in lines:
            print(line)
        return 1

    fields = lines[-1].split("\t")
    if len(fields) < 9 or fields[0] != ORDER_NO:
        print("[失败] 写入后的运单与预期不一致：{0}".format(lines[-1]))
        return 1

    print("[通过] 已写入演示运单 {0}".format(ORDER_NO))
    print("  状态：{0}（运送中，天津已发车，济南尚未到货）".format(fields[1]))
    print("  始发站：{0} {1}".format(fields[2], fields[3]))
    print("  目的站：{0} {1}".format(fields[4], fields[5]))
    print("  当前站：{0} {1}".format(fields[6], fields[7]))
    print("  轨迹：{0}".format(fields[8].replace(",", " → ")))
    print("  寄件人 张三 13700000001，收件人 李四 13700000002，货物 教材")
    print("  查件：http://127.0.0.1:18080/user/orders/{0}".format(ORDER_NO))
    print("下一步：python demo_check.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
