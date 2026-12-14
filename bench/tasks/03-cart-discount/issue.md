Cart.total() discount is wrong

`Cart.total(discount_percent=10)` subtracts 10 rupees instead of 10 percent.
For a cart whose subtotal is 250, `total(10)` should be 225.0, but it returns 240.0.

Also, a discount below 0 or above 100 makes no sense and should raise ValueError.
