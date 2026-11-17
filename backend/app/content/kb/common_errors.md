# Common Python Errors and How to Fix Them

## SyntaxError
Python could not even read your code. Usual causes: a missing colon after `if`, `for`, `while`, `def` or `else`; unclosed brackets or quotes; using `=` where `==` was meant inside a condition.
Fix: look at the line Python points to AND the line just before it: the real mistake is often one line earlier.

## IndentationError
Python uses indentation (4 spaces) to know which lines belong to a block. "expected an indented block" means the line after a colon is not indented. "unindent does not match" usually means tabs and spaces are mixed.
Fix: use 4 spaces everywhere; configure your editor to insert spaces when you press Tab.

## NameError: name 'x' is not defined
You used a variable or function before creating it, misspelled it (Python is case-sensitive: `Score` and `score` are different), or tried to use a local variable outside the function where it was created (see Scope).

## TypeError
An operation got the wrong type. Classic beginner case: `input()` always returns a string, so `input("Age: ") + 5` fails with "can only concatenate str (not int) to str".
Fix: convert first: `int(input("Age: ")) + 5`. Also appears when calling a function with the wrong number of arguments.

## ValueError
The type is right but the value is not, e.g. `int("hello")` or `int("3.5")`.
Fix: validate input, or wrap the conversion in `try` / `except ValueError`.

## ZeroDivisionError
Dividing by zero with `/`, `//` or `%`. Check the divisor before dividing, or handle it with `try` / `except ZeroDivisionError`.

## IndexError: list index out of range
You asked for a position that does not exist. A list of 3 items has indexes 0, 1, 2, so `my_list[3]` fails. Remember `len(my_list) - 1` is the last valid index, or simply use `my_list[-1]`.

## KeyError
You asked a dictionary for a key it does not have. Use `d.get("key")` (returns None) or `d.get("key", default)`, or check with `if "key" in d:` first.

## AttributeError
You called a method that the object does not have, e.g. `my_list.push(4)` (Python lists use `append`) or calling a string method on a number.

## Reading a traceback
Read a traceback from the BOTTOM up: the last line tells you the error type and message, the line above it shows exactly which line of your file failed.
