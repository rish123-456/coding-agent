days_in_month(1900, 2) returns 29

1900 was not a leap year (century years are leap years only when divisible by 400,
so 2000 was a leap year but 1900 and 2100 are not). `days_in_month(1900, 2)` should be 28.
