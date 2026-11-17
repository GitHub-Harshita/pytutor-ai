# List Comprehensions

## The idea
A list comprehension builds a new list from an existing sequence in one readable line. These two snippets do the same thing:
```python
squares = []
for n in range(1, 6):
    squares.append(n * n)

squares = [n * n for n in range(1, 6)]
print(squares)  # [1, 4, 9, 16, 25]
```
Read it as: "n times n, for every n in range 1 to 5".

## Filtering with if
Add a condition at the end to keep only some items:
```python
evens = [n for n in range(10) if n % 2 == 0]  # [0, 2, 4, 6, 8]
long_words = [w for w in ["hi", "python", "code"] if len(w) > 3]
```

## Dictionary and set comprehensions
The same pattern works with curly braces:
```python
lengths = {w: len(w) for w in ["apple", "kiwi"]}  # {'apple': 5, 'kiwi': 4}
unique_lengths = {len(w) for w in ["apple", "kiwi", "pear"]}  # {4, 5}
```

## When not to use them
If the logic needs several steps, nested ifs, or printing, a normal for loop is clearer. Comprehensions are for building collections, not for side effects.
