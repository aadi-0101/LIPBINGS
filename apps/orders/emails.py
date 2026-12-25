from django.core.mail import send_mail


def send_confirmation(order):
    """Tell the customer the order is confirmed. A mail failure must not break checkout."""
    send_mail(
        f"Your LIPBINGS order {order.order_number} is confirmed",
        f"Thank you for your order.\n\nOrder number: {order.order_number}\n"
        f"Total: Rs. {order.grand_total}\nPayment: {order.get_payment_method_display()}\n\n"
        "We will pack it soon.\nLIPBINGS",
        None, [order.user.email], fail_silently=True)
