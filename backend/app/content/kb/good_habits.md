# Good Coding Habits for Beginners

## Naming (PEP 8)
Use lowercase_with_underscores for variables and functions (`student_age`, `calculate_total`), CapitalizedWords for classes (`StudentRecord`), and UPPER_CASE for constants (`MAX_SCORE`). Pick names that say what the thing holds: `total_marks` beats `t` or `x1`.

## Small functions
A function should do one job. If you can't describe it without using "and", split it. Small functions are easier to test, reuse and debug.

## Debugging step by step
1. Read the error message from the bottom of the traceback.
2. Add `print()` statements (or `print(f"{var=}")`) to see what your variables actually contain.
3. Test with the smallest input that fails.
4. Change one thing at a time and re-run.
Explaining your code line by line out loud ("rubber duck debugging") finds a surprising number of bugs.

## Use the standard library
Before writing something yourself, check if Python already has it: `sum()`, `max()`, `min()`, `sorted()`, `len()`, `enumerate()`, `zip()`, and modules like `math`, `random`, `datetime`, `collections`.

## Practice
Programming is learned by typing, not by reading. After every lesson, change the example, predict the output, run it, and check whether your prediction was right.
