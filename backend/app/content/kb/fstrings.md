# f-strings and String Formatting

## What is an f-string
An f-string is a string with the letter `f` before the opening quote. Anything inside curly braces `{}` is evaluated as Python and inserted into the text:
```python
name = "Priya"
score = 95.5
print(f"{name} scored {score} marks")
```
Output: `Priya scored 95.5 marks`. This is cleaner than joining strings with `+`, and you do not need `str()` around numbers.

## Expressions inside braces
You can put any expression inside the braces, not just variable names:
```python
a, b = 7, 3
print(f"{a} + {b} = {a + b}")
print(f"Name in capitals: {name.upper()}")
```

## Formatting numbers
Add a colon and a format spec after the expression:
```python
pi = 3.14159265
print(f"{pi:.2f}")  # 3.14  (2 decimal places)
print(f"{1234567:,}")  # 1,234,567  (thousands separator)
print(f"{0.856:.1%}")  # 85.6%
print(f"{42:5d}|")  # '   42|'  (width 5)
```

## Debugging shortcut
`f"{x=}"` prints both the name and the value, handy while debugging:
```python
x = 10
print(f"{x=}")  # x=10
```
