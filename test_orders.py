from app.tools.orders import OrderLookup


lookup = OrderLookup()


def show(title, result):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)
    print(result)


# 1. Valid order
show(
    "ORD-1007",
    lookup.lookup("ORD-1007"),
)


# 2. Lowercase + whitespace
show(
    "lowercase + whitespace",
    lookup.lookup("  ord-1007 "),
)


# 3. Unknown order
show(
    "ORD-9999",
    lookup.lookup("ORD-9999"),
)


# 4. Cancelled order
show(
    "ORD-1004",
    lookup.lookup("ORD-1004"),
)


# 5. Shipped order without ETA
show(
    "ORD-1011",
    lookup.lookup("ORD-1011"),
)


# 6. Malformed order ID
try:
    lookup.lookup("ORD-ABC")
except ValueError as error:
    show(
        "Malformed order ID",
        str(error),
    )