# Mutable vs Immutable, and Copying

## Which types can change
Mutable (can be changed in place): list, dict, set.
Immutable (cannot be changed; operations create a new object): int, float, str, bool, tuple.
That is why `s.upper()` returns a NEW string and leaves `s` unchanged, while `my_list.append(x)` changes the list itself and returns None.

## The aliasing surprise
Assignment does not copy a list: both names point to the same list:
```python
a = [1, 2, 3]
b = a
b.append(4)
print(a)  # [1, 2, 3, 4]  -> a changed too!
```
To get an independent copy use `b = a.copy()` or `b = a[:]` or `b = list(a)`. For lists that contain other lists, use `copy.deepcopy(a)`.

## A common bug: x = x.append(...)
`append`, `sort`, `reverse` and `extend` modify the list and return None. Writing `nums = nums.sort()` sets nums to None. Use `nums.sort()` on its own line, or `sorted(nums)` to get a new sorted list.

## Default argument trap
Never use a mutable default like `def add(item, bucket=[])`: the same list is shared across calls. Use `bucket=None` and create the list inside the function.
