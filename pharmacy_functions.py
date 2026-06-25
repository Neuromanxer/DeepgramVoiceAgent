"""
Domino's-style ordering functions with simple coupon application engine.

Functions exported via FUNCTION_MAP:
- `get_menu_item_info(name)` -> info about a menu item
- `place_order(customer_name, items)` -> place an order (items list), applies best coupons
- `lookup_order(order_id)` -> retrieve placed order

This module keeps simple in-memory state for demonstration.
"""

# In-memory storage
ORDERS_DB = {"orders": {}, "next_id": 1}

# Menu: pizzas (prices by size), sides, drinks
MENU = {
    "pizzas": {
        "cheese": {"display": "Cheese Pizza", "prices": {"Small": 7.99, "Medium": 9.99, "Large": 12.99}},
        "pepperoni": {"display": "Pepperoni Pizza", "prices": {"Small": 8.99, "Medium": 10.99, "Large": 13.99}},
        "meat_lovers": {"display": "Meat Lovers Pizza", "prices": {"Small": 9.49, "Medium": 11.99, "Large": 14.99}},
        "veggie": {"display": "Veggie Pizza", "prices": {"Small": 8.49, "Medium": 10.49, "Large": 13.49}}
    },
    "sides": {
        "breadsticks": {"display": "Breadsticks", "price": 4.99},
        "chicken_wings": {"display": "Chicken Wings", "price": 6.99},
        "salad": {"display": "Garden Salad", "price": 3.99}
    },
    "drinks": {
        "soda": {"display": "2L Soda", "price": 2.49},
        "water": {"display": "Bottled Water", "price": 1.99}
    }
}

# Coupon rules implemented in a small engine. We try combinations and pick best total saving.
COUPONS = [
    "BOGO_PIZZA",    # Buy one pizza get one (equal or lesser) free (applies by pairs)
    "HALF_SECOND",   # 50% off second pizza (single best pair)
    "SIDES_2FOR5",   # Any 2 sides for $5
    "FIVE_OFF_25"    # $5 off orders with subtotal >= $25
]


def _find_menu_item(category, name):
    cat = MENU.get(category, {})
    return cat.get(name.lower())


def get_menu_item_info(item_name):
    """Return info about an item across categories."""
    name = item_name.lower()
    # search categories
    for category in ("pizzas", "sides", "drinks"):
        cat = MENU.get(category, {})
        if name in cat:
            item = cat[name]
            info = {"category": category, "display": item.get("display")}
            if category == "pizzas":
                info["prices"] = item["prices"]
            else:
                info["price"] = item["price"]
            return info
    return {"error": f"Menu item '{item_name}' not found"}


def _price_for_line(item):
    """Compute price for a single order line (before coupons).

    Line format: {"category":"pizza|side|drink","name":...,"size":optional,"quantity":int,"toppings":list}
    Toppings charge $1 each per pizza.
    """
    qty = int(item.get("quantity", 1))
    category = item.get("category")
    name = item.get("name", "").lower()
    base = 0.0
    if category == "pizza":
        menu_item = _find_menu_item("pizzas", name)
        if not menu_item:
            raise ValueError(f"Unknown pizza: {name}")
        size = item.get("size", "Medium")
        price = menu_item["prices"].get(size)
        if price is None:
            raise ValueError(f"Unknown size {size} for {name}")
        toppings = item.get("toppings", []) or []
        topping_charge = len(toppings) * 1.0
        base = (price + topping_charge) * qty
    elif category == "side":
        menu_item = _find_menu_item("sides", name)
        if not menu_item:
            raise ValueError(f"Unknown side: {name}")
        base = menu_item["price"] * qty
    elif category == "drink":
        menu_item = _find_menu_item("drinks", name)
        if not menu_item:
            raise ValueError(f"Unknown drink: {name}")
        base = menu_item["price"] * qty
    else:
        raise ValueError(f"Unknown category: {category}")
    return round(base, 2)


def _apply_bogo_pizza(lines):
    """Apply BOGO on pizzas: for every two pizzas, the lesser-priced is free.
    Returns discount amount.
    """
    pizza_prices = []
    for line in lines:
        if line["category"] == "pizza":
            # expand per-quantity to separate prices
            unit_price = round(_price_for_line({**line, "quantity": 1}), 2)
            for _ in range(int(line.get("quantity", 1))):
                pizza_prices.append(unit_price)
    pizza_prices.sort(reverse=True)
    discount = 0.0
    # pair highest with next highest; every second of pair is free (lesser of pair)
    for i in range(0, len(pizza_prices) - 1, 2):
        discount += pizza_prices[i+1]
    return round(discount, 2)


def _apply_half_second(lines):
    """Apply 50% off the second pizza (single best pair)."""
    pizza_prices = []
    for line in lines:
        if line["category"] == "pizza":
            unit_price = round(_price_for_line({**line, "quantity": 1}), 2)
            for _ in range(int(line.get("quantity", 1))):
                pizza_prices.append(unit_price)
    if len(pizza_prices) < 2:
        return 0.0
    pizza_prices.sort(reverse=True)
    # best is to take 50% of the second most expensive pizza in sorted list
    discount = 0.5 * pizza_prices[1]
    return round(discount, 2)


def _apply_sides_2for5(lines):
    """Two sides for $5: for each pair of sides, price becomes $5 for the pair if that is cheaper."""
    side_unit_prices = []
    for line in lines:
        if line["category"] == "side":
            unit_price = round(_price_for_line({**line, "quantity": 1}), 2)
            for _ in range(int(line.get("quantity", 1))):
                side_unit_prices.append(unit_price)
    side_unit_prices.sort(reverse=True)
    discount = 0.0
    # For each pair, if sum > 5, discount = sum - 5
    for i in range(0, len(side_unit_prices) - 1, 2):
        pair_sum = side_unit_prices[i] + side_unit_prices[i+1]
        if pair_sum > 5.0:
            discount += (pair_sum - 5.0)
    return round(discount, 2)


def _apply_five_off_25(subtotal):
    return 5.0 if subtotal >= 25.0 else 0.0


def _compute_best_discount(lines, subtotal):
    """Try combinations of coupons (simple power set) and return best discount and applied coupons list."""
    # For small coupon set, brute force combinations
    from itertools import combinations

    best = {"discount": 0.0, "applied": []}
    all_coupons = COUPONS
    # consider any subset
    for r in range(len(all_coupons) + 1):
        for combo in combinations(all_coupons, r):
            discount = 0.0
            if "BOGO_PIZZA" in combo:
                discount += _apply_bogo_pizza(lines)
            if "HALF_SECOND" in combo:
                discount += _apply_half_second(lines)
            if "SIDES_2FOR5" in combo:
                discount += _apply_sides_2for5(lines)
            if "FIVE_OFF_25" in combo:
                discount += _apply_five_off_25(subtotal - discount)  # conservative

            if discount > best["discount"]:
                best = {"discount": round(discount, 2), "applied": list(combo)}
    return best


def place_order(customer_name, items):
    """Place an order.

    items: list of lines. Each line is a dict:
      - category: "pizza"|"side"|"drink"
      - name: menu key (e.g. 'pepperoni')
      - size: for pizzas 'Small'|'Medium'|'Large' (optional, default Medium)
      - quantity: int
      - toppings: optional list

    Returns order summary with applied coupons and totals.
    """
    if not isinstance(items, list) or len(items) == 0:
        return {"error": "items must be a non-empty list"}

    # Validate & compute line totals
    lines = []
    subtotal = 0.0
    for line in items:
        try:
            price = _price_for_line(line)
        except Exception as e:
            return {"error": str(e)}
        lines.append({**line, "line_total": price})
        subtotal += price
    subtotal = round(subtotal, 2)

    best = _compute_best_discount(lines, subtotal)
    total = round(max(0.0, subtotal - best["discount"]), 2)

    order_id = ORDERS_DB["next_id"]
    ORDERS_DB["next_id"] += 1

    order = {
        "id": order_id,
        "customer": customer_name,
        "lines": lines,
        "subtotal": subtotal,
        "discount": best["discount"],
        "applied_coupons": best["applied"],
        "total": total,
        "status": "placed"
    }
    ORDERS_DB["orders"][order_id] = order

    return {"order_id": order_id, "subtotal": subtotal, "discount": best["discount"], "total": total, "applied_coupons": best["applied"]}


def lookup_order(order_id):
    order = ORDERS_DB["orders"].get(int(order_id))
    if order:
        return order
    return {"error": f"Order {order_id} not found"}


# Function mapping dictionary
FUNCTION_MAP = {
    'get_menu_item_info': get_menu_item_info,
    'place_order': place_order,
    'lookup_order': lookup_order
}