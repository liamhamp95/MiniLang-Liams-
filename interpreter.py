"""Runtime for the MiniLang syntax parsed by :mod:`parser`.

Typical use::

    from lexer import Lexer
    from parser import Parser
    from interpreter import Interpreter

    tree = Parser(Lexer('let x = 2 + 3; display(x);').tokenize()).parse_program()
    Interpreter().execute(tree)

``display`` writes to standard output. Variables live in ``environment`` and
can be inspected after execution, which is useful when embedding MiniLang.
"""

import math
import operator

from minilang_tokens import TokenType


class InterpreterError(Exception):
    """An error raised while evaluating a syntactically valid MiniLang program."""


class Interpreter:
    def __init__(self, trace=False, output=print):
        self.environment = {}
        self.trace = trace
        self.output = output

    def log(self, message):
        if self.trace:
            self.output(f"[RUN] {message}")

    def error(self, message):
        raise InterpreterError(f"Runtime error: {message}")

    def execute(self, program):
        """Run a program AST and return its environment."""
        if not isinstance(program, dict) or program.get("type") != "program":
            self.error("expected a program AST.")
        for statement in program.get("statements", []):
            self.execute_statement(statement)
        return self.environment

    def execute_statement(self, node):
        kind = node.get("type")
        if kind == "declaration":
            name = node["name"]
            if name in self.environment:
                self.error(f"variable '{name}' is already declared.")
            self.environment[name] = self.evaluate(node["value"])
            self.log(f"Declare {name} = {self.environment[name]!r}")
            return
        if kind == "assignment":
            self.evaluate(node)
            return
        if kind == "display":
            self.output(self.format_value(self.evaluate(node["value"])))
            return
        if kind == "expression_statement":
            self.evaluate(node["expression"])
            return
        self.error(f"unknown statement type '{kind}'.")

    def evaluate(self, node):
        kind = node.get("type")
        if kind in ("number", "string"):
            return node["value"]
        if kind == "variable":
            name = node["name"]
            if name not in self.environment:
                self.error(f"undefined variable '{name}'.")
            return self.environment[name]
        if kind == "assignment":
            name = node["name"]
            if name not in self.environment:
                self.error(f"cannot assign to undeclared variable '{name}'.")
            value = self.evaluate(node["value"])
            self.environment[name] = value
            self.log(f"Assign {name} = {value!r}")
            return value
        if kind == "unary":
            value = self.evaluate(node["operand"])
            operation = node["operator"]
            if operation == TokenType.PLUS:
                return self.require_number(value, "unary +")
            if operation == TokenType.MINUS:
                return -self.require_number(value, "unary -")
            if operation == TokenType.NOT:
                return not self.truthy(value)
            self.error(f"unknown unary operator '{operation}'.")
        if kind == "binary":
            return self.evaluate_binary(node)
        if kind == "conditional":
            branch = node["then_branch"] if self.truthy(self.evaluate(node["condition"])) else node["else_branch"]
            return self.evaluate_branch(branch)
        if kind == "call":
            return self.call_function(node["name"], [self.evaluate(arg) for arg in node["arguments"]])
        self.error(f"unknown expression type '{kind}'.")

    def evaluate_branch(self, branch):
        if branch.get("type") in ("display", "declaration", "assignment"):
            self.execute_statement(branch)
            # Statement branches are actions and have no value.
            return None
        return self.evaluate(branch)

    def evaluate_binary(self, node):
        operation = node["operator"]
        left = self.evaluate(node["left"])
        # Logical operators short circuit and always return a boolean.
        if operation == TokenType.AND:
            return self.truthy(left) and self.truthy(self.evaluate(node["right"]))
        if operation == TokenType.OR:
            return self.truthy(left) or self.truthy(self.evaluate(node["right"]))
        right = self.evaluate(node["right"])

        arithmetic = {
            TokenType.PLUS: operator.add,
            TokenType.MINUS: operator.sub,
            TokenType.MULTIPLY: operator.mul,
            TokenType.DIVIDE: operator.truediv,
            TokenType.MODULO: operator.mod,
            TokenType.POWER: operator.pow,
        }
        comparisons = {
            TokenType.EQUAL: operator.eq,
            TokenType.NOT_EQUAL: operator.ne,
            TokenType.LESS: operator.lt,
            TokenType.LESS_EQUAL: operator.le,
            TokenType.GREATER: operator.gt,
            TokenType.GREATER_EQUAL: operator.ge,
        }
        if operation in arithmetic:
            if operation == TokenType.PLUS and isinstance(left, str) and isinstance(right, str):
                return left + right
            left = self.require_number(left, "arithmetic")
            right = self.require_number(right, "arithmetic")
            if operation in (TokenType.DIVIDE, TokenType.MODULO) and right == 0:
                self.error("division by zero.")
            try:
                result = arithmetic[operation](left, right)
            except (ArithmeticError, OverflowError, ValueError) as exc:
                self.error(f"invalid arithmetic operation: {exc}.")
            if isinstance(result, complex):
                self.error("complex numbers are not supported.")
            return result
        if operation in comparisons:
            try:
                return comparisons[operation](left, right)
            except TypeError:
                self.error(f"cannot compare {type(left).__name__} with {type(right).__name__}.")
        self.error(f"unknown binary operator '{operation}'.")

    def call_function(self, name, arguments):
        functions = {
            "abs": (abs, 1, 1),
            "sqrt": (math.sqrt, 1, 1),
            "min": (min, 1, None),
            "max": (max, 1, None),
            "pow": (pow, 2, 2),
            "average": (self.average, 2, 2),
        }
        if name not in functions:
            self.error(f"unknown function '{name}'.")
        function, minimum, maximum = functions[name]
        if len(arguments) < minimum or (maximum is not None and len(arguments) > maximum):
            expected = str(minimum) if minimum == maximum else f"at least {minimum}"
            self.error(f"function '{name}' expects {expected} argument(s), got {len(arguments)}.")
        if name in ("abs", "sqrt", "min", "max", "pow", "average"):
            arguments = [self.require_number(arg, f"function '{name}'") for arg in arguments]
        if name == "sqrt" and arguments[0] < 0:
            self.error("sqrt is undefined for negative numbers.")
        try:
            result = function(*arguments)
        except (ArithmeticError, OverflowError, ValueError) as exc:
            self.error(f"function '{name}' failed: {exc}.")
        if isinstance(result, complex):
            self.error(f"function '{name}' produced a complex number.")
        self.log(f"Call {name}{tuple(arguments)} = {result!r}")
        return result

    @staticmethod
    def average(x, y):
        """Our custom function: the arithmetic mean of two numbers."""
        return (x + y) / 2

    def require_number(self, value, context):
        # bool subclasses int in Python, but treating true as 1 is surprising here.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self.error(f"{context} requires a number, got {type(value).__name__}.")
        return value

    @staticmethod
    def truthy(value):
        """MiniLang uses zero/empty string as false and other values as true."""
        return bool(value)

    @staticmethod
    def format_value(value):
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)
