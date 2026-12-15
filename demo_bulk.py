# -*- coding: utf-8 -*-
"""写入 100 张演示运单。

在仓库根目录执行：

    python demo_bulk.py

单号固定为 LD20261215D00000000001 到 LD20261215D00000000100。
重复执行会先删掉这 100 张再写入，其它订单不动。
路线按现有 10 条线路的最短路固化，状态覆盖待审批、在途、派送和已完成。
"""

import os
import shutil
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

DB_HOST = "127.0.0.1"
DB_PORT = "3308"
DB_NAME = "logistics"
DB_USER = "root"
DB_PASSWORD = "123456"

PREFIX = "LD20261215D"
COUNT = 100

EDGES = {
    (1, 2): 137, (1, 4): 690, (2, 3): 320, (3, 4): 440, (3, 5): 620,
    (4, 7): 520, (5, 6): 300, (5, 7): 540, (5, 8): 280, (6, 8): 175,
}

SURNAMES = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜")
GIVEN = ["一诺", "子轩", "雨桐", "浩然", "思远", "欣怡", "俊杰", "诗涵", "明哲", "婉清",
         "嘉树", "清和", "景行", "安然", "知夏", "修远", "晚宁", "怀瑾", "书白", "望舒"]
GOODS = ["教材", "文件", "衣服", "茶叶", "零件", "书籍", "样品", "礼盒", "文具", "药品", "面料", "相册"]
REJECT_REASONS = ["路线暂不承运", "收件信息不完整", "超出本线承运范围"]
REFUSE_REASONS = ["收件人拒收", "地址无法投递", "联系不上收件人"]

KINDS = (
    ["WAITING"] * 15
    + ["AWAITING_RECEIPT"] * 12
    + ["APPROVED"] * 10
    + ["TRANSIT"] * 12
    + ["AT_HUB"] * 8
    + ["AT_DEST"] * 8
    + ["DELIVERING"] * 8
    + ["RECEIVED"] * 15
    + ["REJECTED"] * 6
    + ["CANCELLED"] * 4
    + ["REFUSED"] * 2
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


def quote(value):
    if value is None:
        return "NULL"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def neighbors():
    graph = {i: {} for i in range(1, 9)}
    for (a, b), km in EDGES.items():
        graph[a][b] = km
        graph[b][a] = km
    return graph


def shortest(graph, start, goal):
    import heapq
    dist = {start: 0}
    prev = {}
    heap = [(0, start)]
    while heap:
        cost, node = heapq.heappop(heap)
        if node == goal:
            break
        if cost != dist.get(node):
            continue
        for nxt, km in graph[node].items():
            cand = cost + km
            if cand < dist.get(nxt, 10 ** 9):
                dist[nxt] = cand
                prev[nxt] = node
                heapq.heappush(heap, (cand, nxt))
    path = [goal]
    while path[-1] != start:
        path.append(prev[path[-1]])
    path.reverse()
    return path, dist[goal]


def freight(weight, volume, km):
    volumetric = (Decimal(volume) / Decimal(6000))
    raw = max(Decimal(weight), volumetric)
    if raw < 1:
        chargeable = Decimal(1)
    elif raw < 10:
        chargeable = (raw * 10).to_integral_value(rounding=ROUND_HALF_UP)
        if chargeable < raw * 10:
            chargeable += 1
        chargeable = chargeable / Decimal(10)
    else:
        chargeable = raw.to_integral_value(rounding=ROUND_HALF_UP)
        if chargeable < raw:
            chargeable += 1
    extra = max(chargeable - 1, Decimal(0))
    if km <= 200:
        first, add = Decimal(18), Decimal(5)
    elif km <= 1000:
        first, add = Decimal(22), Decimal(8)
    else:
        first, add = Decimal(23), Decimal(10)
    return int((first + extra * add).to_integral_value(rounding=ROUND_HALF_UP))


def station_user(station_id):
    return "st{0:03d}".format(station_id)


def postman_user(station_id, index):
    base = (station_id - 1) * 2 + 1 + (index % 2)
    return "pm{0:03d}".format(base)


def build_orders():
    graph = neighbors()
    pairs = [(a, b) for a in range(1, 9) for b in range(1, 9) if a != b]
    orders = []
    for i, kind in enumerate(KINDS, start=1):
        origin, dest = pairs[(i * 3) % len(pairs)]
        path, km = shortest(graph, origin, dest)
        if kind == "AT_HUB" and len(path) < 3:
            kind = "TRANSIT"
        weight = Decimal(str(round(0.4 + (i % 9) * 0.7, 2)))
        volume = 1500 + (i % 11) * 2800
        price = freight(weight, volume, km)
        orders.append({
            "no": PREFIX + "{0:011d}".format(i),
            "kind": kind,
            "sender": SURNAMES[i % len(SURNAMES)] + GIVEN[i % len(GIVEN)],
            "sender_phone": "138{0:08d}".format(10000000 + i),
            "receiver": SURNAMES[(i + 7) % len(SURNAMES)] + GIVEN[(i + 3) % len(GIVEN)],
            "receiver_phone": "139{0:08d}".format(20000000 + i),
            "origin": origin,
            "dest": dest,
            "path": path,
            "km": km,
            "goods": GOODS[i % len(GOODS)],
            "weight": weight,
            "volume": volume,
            "price": price,
            "age": 30 + i * 17,
            "trip": "T{0:03d}".format(100 + i),
            "postman": postman_user(dest, i),
            "reason": REJECT_REASONS[i % len(REJECT_REASONS)],
            "refuse": REFUSE_REASONS[i % len(REFUSE_REASONS)],
        })
    return orders


def minutes(base, delta=0):
    return "DATE_SUB(NOW(), INTERVAL {0} MINUTE)".format(max(base + delta, 1))


def route_sql(order):
    kind = order["kind"]
    path = order["path"]
    n = len(path)
    age = order["age"]
    lines = []
    if kind in ("WAITING", "REJECTED", "CANCELLED"):
        return lines

    # 已到达且尚未离开的站。在途时为 None，表示上一站已经发车。
    if kind == "AWAITING_RECEIPT":
        hold = 1
        departed_through = 0
    elif kind == "APPROVED":
        hold = 1
        departed_through = 0
    elif kind == "AT_HUB":
        hold = 2 if n >= 3 else 1
        departed_through = hold - 1
    elif kind == "TRANSIT":
        hold = None
        departed_through = 1 + (order["age"] % (n - 1))
    elif kind in ("AT_DEST", "DELIVERING", "RECEIVED", "REFUSED"):
        hold = n
        departed_through = n - 1
    else:
        hold = 1
        departed_through = 0

    for seq, station_id in enumerate(path, start=1):
        status = "PENDING"
        depart = "NULL"
        arrived = "NULL"
        operator = "NULL"
        trip = "NULL"
        postman = "NULL"
        if seq < hold if hold else seq <= departed_through:
            status = "ARRIVED"
            arrived = minutes(age, -seq * 20)
            depart = minutes(age, -seq * 20 + 15)
            operator = "(SELECT id FROM operator WHERE username = {0})".format(quote(station_user(station_id)))
        elif hold and seq == hold and kind != "AWAITING_RECEIPT":
            status = "ARRIVED"
            arrived = minutes(age, -seq * 20)
            operator = "(SELECT id FROM operator WHERE username = {0})".format(quote(station_user(station_id)))
        elif kind == "TRANSIT" and seq == departed_through + 1:
            trip = quote(order["trip"])
        if kind == "APPROVED" and seq == 2:
            trip = "NULL"
        if kind in ("DELIVERING", "RECEIVED", "REFUSED") and seq == n:
            postman = "(SELECT id FROM postman WHERE username = {0})".format(quote(order["postman"]))
            if kind == "DELIVERING":
                status = "DELIVERING"
            elif kind == "RECEIVED":
                status = "SIGNED"
            else:
                status = "REFUSED"
            arrived = minutes(age, -30)
            operator = "(SELECT id FROM operator WHERE username = {0})".format(quote(station_user(station_id)))
        if kind == "TRANSIT" and seq == departed_through:
            depart = minutes(age, -10)
        planned = "DATE_ADD(NOW(), INTERVAL {0} HOUR)".format(seq)
        lines.append(
            "INSERT INTO order_route (order_id, seq, station_id, arrive_trip_no, planned_time, "
            "depart_time, actual_arrive_time, arrive_operator_id, postman_id, status) "
            "SELECT o.id, {seq}, {station}, {trip}, {planned}, {depart}, {arrived}, {operator}, {postman}, {status} "
            "FROM delivery_order o WHERE o.order_no = {no};".format(
                seq=seq,
                station=station_id,
                trip=trip,
                planned=planned,
                depart=depart,
                arrived=arrived,
                operator=operator,
                postman=postman,
                status=quote(status),
                no=quote(order["no"]),
            )
        )
    return lines


def order_columns(order):
    kind = order["kind"]
    path = order["path"]
    n = len(path)
    age = order["age"]
    state = {
        "WAITING": "WAITING",
        "AWAITING_RECEIPT": "AWAITING_RECEIPT",
        "APPROVED": "APPROVED",
        "TRANSIT": "SENDING",
        "AT_HUB": "SENDING",
        "AT_DEST": "SENDING",
        "DELIVERING": "DELIVERING",
        "RECEIVED": "RECEIVED",
        "REJECTED": "REJECTED",
        "CANCELLED": "CANCELLED",
        "REFUSED": "REFUSED",
    }[kind]
    has_route = kind not in ("WAITING", "REJECTED", "CANCELLED")
    priced = kind not in ("WAITING", "AWAITING_RECEIPT", "REJECTED", "CANCELLED")
    approved = kind not in ("WAITING", "REJECTED", "CANCELLED")
    if kind == "TRANSIT":
        current_seq = 1 + (age % (n - 1))
        current_station = path[current_seq - 1]
    elif kind == "AT_HUB":
        current_seq = 2 if n >= 3 else 1
        current_station = path[current_seq - 1]
    elif kind in ("AT_DEST", "DELIVERING", "RECEIVED", "REFUSED"):
        current_seq = n
        current_station = path[-1]
    elif has_route:
        current_seq = 1
        current_station = path[0]
    else:
        current_seq = None
        current_station = None

    if kind == "WAITING":
        deadline = "DATE_ADD(NOW(), INTERVAL 2 DAY)"
    elif kind == "REJECTED":
        deadline = minutes(age, 5)
    else:
        deadline = minutes(age, -30)

    price_sql = str(order["price"]) if priced or kind == "AWAITING_RECEIPT" else "NULL"
    final_price = str(order["price"]) if priced else "NULL"
    actual_w = str(order["weight"]) if priced else "NULL"
    actual_v = str(order["volume"]) if priced else "NULL"
    confirmed = minutes(age, -25) if priced else "NULL"
    confirmer = "(SELECT id FROM operator WHERE username = {0})".format(
        quote(station_user(order["origin"]))) if priced else "NULL"
    receipt_at = confirmed
    approve_by = "(SELECT id FROM operator WHERE username = 'admin')" if approved else "NULL"
    approve_time = minutes(age, -40) if approved else "NULL"
    reject = quote(order["reason"]) if kind == "REJECTED" else "NULL"
    refuse = quote(order["refuse"]) if kind == "REFUSED" else "NULL"
    refuse_time = minutes(age, -5) if kind == "REFUSED" else "NULL"
    receive_time = minutes(age, -5) if kind == "RECEIVED" else "NULL"
    cancel_time = minutes(age, -5) if kind == "CANCELLED" else "NULL"
    forward = str(n) if has_route else "NULL"
    current_seq_sql = str(current_seq) if current_seq else "NULL"
    current_station_sql = str(current_station) if current_station else "NULL"

    return (
        "({no}, {sender}, {sphone}, {receiver}, {rphone}, {origin}, {dest}, {goods}, "
        "{weight}, {volume}, {quoted}, {actual_v}, {actual_w}, {price}, {confirmed}, {confirmer}, {receipt}, "
        "{state}, {seq}, {station}, {deadline}, {approve_by}, {approve_time}, {reject}, {refuse}, {refuse_time}, "
        "{receive_time}, {cancel_time}, {forward}, {created})"
    ).format(
        no=quote(order["no"]),
        sender=quote(order["sender"]),
        sphone=quote(order["sender_phone"]),
        receiver=quote(order["receiver"]),
        rphone=quote(order["receiver_phone"]),
        origin=order["origin"],
        dest=order["dest"],
        goods=quote(order["goods"]),
        weight=order["weight"],
        volume=order["volume"],
        quoted=order["price"] if kind != "REJECTED" else "NULL",
        actual_v=actual_v,
        actual_w=actual_w,
        price=final_price,
        confirmed=confirmed,
        confirmer=confirmer,
        receipt=receipt_at,
        state=quote(state),
        seq=current_seq_sql,
        station=current_station_sql,
        deadline=deadline,
        approve_by=approve_by,
        approve_time=approve_time,
        reject=reject,
        refuse=refuse,
        refuse_time=refuse_time,
        receive_time=receive_time,
        cancel_time=cancel_time,
        forward=forward,
        created=minutes(age, 0),
    )


def sql_script(orders):
    values = ",\n".join(order_columns(order) for order in orders)
    routes = "\n".join(line for order in orders for line in route_sql(order))
    return """
START TRANSACTION;
DELETE FROM delivery_order WHERE order_no LIKE '{prefix}%';
INSERT INTO delivery_order (
    order_no, sender_name, sender_phone, receiver_name, receiver_phone,
    from_station_id, to_station_id, goods_desc,
    weight, volume_cm3, quoted_price,
    actual_volume_cm3, actual_weight, price,
    price_confirmed_at, price_confirmed_operator, receipt_confirmed_at,
    state, current_seq, current_station_id,
    approve_deadline, approve_by, approve_time,
    reject_reason, refuse_reason, refuse_time, receive_time, cancel_time,
    forward_station_count, create_time
) VALUES
{values};
{routes}
COMMIT;
""".format(prefix=PREFIX, values=values, routes=routes)


def run_mysql(executable, sql, query=False):
    env = os.environ.copy()
    env["MYSQL_PWD"] = DB_PASSWORD
    args = [
        executable, "--protocol=TCP", "-h" + DB_HOST, "-P" + DB_PORT, "-u" + DB_USER,
        "--default-character-set=utf8mb4", "--connect-timeout=8", DB_NAME,
    ]
    if query:
        args[6:6] = ["-N", "-B"]
    completed = subprocess.run(args, input=sql.encode("utf-8"), capture_output=True, env=env, check=False)
    text = completed.stdout.decode("utf-8", "replace") + completed.stderr.decode("utf-8", "replace")
    lines = []
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("mysql:") or cleaned.upper().startswith("WARNING:"):
            continue
        lines.append(cleaned)
    return completed.returncode, lines


def main():
    configure_output()
    if len(KINDS) != COUNT:
        print("[失败] 状态分配不是 {0} 张，实际 {1}。".format(COUNT, len(KINDS)))
        return 1
    executable = find_mysql()
    if not executable:
        print("[失败] 找不到 mysql 客户端。")
        return 1
    orders = build_orders()
    code, lines = run_mysql(executable, sql_script(orders))
    if code != 0:
        print("[失败] 写入 100 张演示运单失败。")
        for line in lines[-30:]:
            print(line)
        return 1
    code, lines = run_mysql(
        executable,
        "SELECT state, COUNT(*) FROM delivery_order WHERE order_no LIKE '{0}%' GROUP BY state ORDER BY state;".format(PREFIX),
        query=True,
    )
    if code != 0:
        print("[失败] 写入后无法核对数量。")
        return 1
    total = 0
    print("[通过] 已写入演示运单 {0}00000000001 至 {0}00000000100".format(PREFIX))
    for line in lines:
        state, count = line.split("\t")
        total += int(count)
        print("  {0} {1}".format(state, count))
    print("  合计 {0}".format(total))
    if total != COUNT:
        print("[失败] 库里的演示运单不是 {0} 张。".format(COUNT))
        return 1
    print("  查件示例：http://127.0.0.1:18080/user/orders/{0}".format(orders[0]["no"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
