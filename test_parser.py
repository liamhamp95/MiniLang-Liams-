import io
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from lexer import Lexer
from minilang_tokens import TokenType
from parser import Parser


ROOT = Path(__file__).resolve().parent


def parse(source, trace=False):
    parser = Parser(Lexer(source).tokenize(), trace=trace)
    tree = parser.parse_program()
    assert parser.current().token_type == TokenType.EOF
    return tree


def expression(source):
    parser = Parser(Lexer(source).tokenize())
    tree = parser.parse_expression()
    assert parser.current().token_type == TokenType.EOF
    return tree


def shape(node):
    """A compact tree notation for checking grouping independently of formatting."""
    if node["type"] in ("number", "string"):
        return node["value"]
    if node["type"] == "variable":
        return node["name"]
    if node["type"] == "unary":
        return (node["operator"], shape(node["operand"]))
    if node["type"] == "binary":
        return (node["operator"], shape(node["left"]), shape(node["right"]))
    raise AssertionError("Unexpected node: " + repr(node))


class ParserTests(unittest.TestCase):
    def test_empty_program_and_comments(self):
        for source in ("", " \n\t", "// nothing here\n// another comment"):
            with self.subTest(source=source):
                self.assertEqual(parse(source), {"type": "program", "statements": []})

    def test_complete_statement_sequence(self):
        nodes = parse('let x = 5; x = x + 2; display(x);')["statements"]
        self.assertEqual([n["type"] for n in nodes], ["declaration", "assignment", "display"])
        self.assertEqual(nodes[0]["name"], "x")
        self.assertEqual(nodes[1]["value"]["operator"], TokenType.PLUS)
        self.assertEqual(nodes[2]["value"], {"type": "variable", "name": "x"})

    def test_expression_statements(self):
        nodes = parse("3 + 4 * 2; average(2, 4); x + 1;")["statements"]
        self.assertTrue(all(node["type"] == "expression_statement" for node in nodes))
        self.assertEqual(shape(nodes[0]["expression"]), ("PLUS", 3, ("MULTIPLY", 4, 2)))
        self.assertEqual(nodes[1]["expression"]["name"], "average")
        self.assertEqual(shape(nodes[2]["expression"]), ("PLUS", "x", 1))

    def test_arithmetic_precedence(self):
        cases = {
            "3 + 4 * 2": ("PLUS", 3, ("MULTIPLY", 4, 2)),
            "(3 + 4) * 2": ("MULTIPLY", ("PLUS", 3, 4), 2),
            "10 - 3 + 2": ("PLUS", ("MINUS", 10, 3), 2),
            "20 / 5 / 2": ("DIVIDE", ("DIVIDE", 20, 5), 2),
            "10 % 3 * 2": ("MULTIPLY", ("MODULO", 10, 3), 2),
            "2 * 3 ^ 4": ("MULTIPLY", 2, ("POWER", 3, 4)),
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(shape(expression(source)), expected)

    def test_power_associativity_and_signs(self):
        cases = {
            "2 ^ 3 ^ 2": ("POWER", 2, ("POWER", 3, 2)),
            "-2 ^ 2": ("MINUS", ("POWER", 2, 2)),
            "(-2) ^ 2": ("POWER", ("MINUS", 2), 2),
            "2 ^ -3": ("POWER", 2, ("MINUS", 3)),
            "2 ^ -3 ^ 2": ("POWER", 2, ("MINUS", ("POWER", 3, 2))),
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(shape(expression(source)), expected)

    def test_unary_and_parentheses(self):
        cases = {
            "+5": ("PLUS", 5),
            "-5": ("MINUS", 5),
            "-(3 + 2)": ("MINUS", ("PLUS", 3, 2)),
            "--5": ("MINUS", ("MINUS", 5)),
            "!(5 == 5)": ("NOT", ("EQUAL", 5, 5)),
            "((3))": 3,
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(shape(expression(source)), expected)

    def test_decimal_numbers(self):
        self.assertEqual(shape(expression("2.5 * 4")), ("MULTIPLY", 2.5, 4))

    def test_each_comparison_operator(self):
        for symbol, token_type in (("<", "LESS"), ("<=", "LESS_EQUAL"),
                                   (">", "GREATER"), (">=", "GREATER_EQUAL"),
                                   ("==", "EQUAL"), ("!=", "NOT_EQUAL")):
            with self.subTest(symbol=symbol):
                self.assertEqual(shape(expression("1 " + symbol + " 2")), (token_type, 1, 2))

    def test_comparison_and_equality_precedence(self):
        self.assertEqual(shape(expression("1 + 2 < 4 == 5 > 3")),
                         ("EQUAL", ("LESS", ("PLUS", 1, 2), 4), ("GREATER", 5, 3)))

    def test_boolean_precedence(self):
        self.assertEqual(shape(expression("1 < 2 || 3 == 4 && !(5 != 6)")),
                         ("OR", ("LESS", 1, 2),
                          ("AND", ("EQUAL", 3, 4), ("NOT", ("NOT_EQUAL", 5, 6)))))
        self.assertEqual(shape(expression("!x == y")), ("EQUAL", ("NOT", "x"), "y"))

    def test_boolean_handout_examples(self):
        nodes = parse('display(10 > 5 && 3 < 4); display(!(5 == 5));')["statements"]
        self.assertEqual(shape(nodes[0]["value"]), ("AND", ("GREATER", 10, 5), ("LESS", 3, 4)))
        self.assertEqual(shape(nodes[1]["value"]), ("NOT", ("EQUAL", 5, 5)))

    def test_strings_and_comments(self):
        nodes = parse('let text = "Hello // friend"; // ignored\ndisplay(text); display("");')["statements"]
        self.assertEqual(nodes[0]["value"]["value"], "Hello // friend")
        self.assertEqual(nodes[2]["value"]["value"], "")

    def test_curly_quotes_and_final_display_without_semicolon(self):
        nodes = parse('let x = 5; let y = x * 3; display(y); display(“Hello”)')["statements"]
        self.assertEqual(nodes[-1], {"type": "display", "value": {"type": "string", "value": "Hello"}})

    def test_builtin_function_calls(self):
        for source, name, count in (("abs(-12)", "abs", 1), ("sqrt(9)", "sqrt", 1),
                                    ("min(1, 2)", "min", 2), ("max(1, 2)", "max", 2),
                                    ("pow(2, 4)", "pow", 2)):
            with self.subTest(source=source):
                tree = expression(source)
                self.assertEqual(tree["type"], "call")
                self.assertEqual(tree["name"], name)
                self.assertEqual(len(tree["arguments"]), count)

    def test_nested_function_calls(self):
        tree = expression("max(abs(-12), min(20, pow(2,3)))")
        self.assertEqual(tree["name"], "max")
        self.assertEqual(tree["arguments"][0]["name"], "abs")
        self.assertEqual(tree["arguments"][1]["name"], "min")
        self.assertEqual(tree["arguments"][1]["arguments"][1]["name"], "pow")

    def test_custom_function_syntax(self):
        self.assertEqual(expression("average(2, 4)")["name"], "average")
        self.assertEqual(expression("factorial(5)")["name"], "factorial")
        self.assertEqual(expression("custom()")["arguments"], [])

    def test_assignment_inside_display(self):
        node = parse("display(x = 100 / x);")["statements"][0]["value"]
        self.assertEqual(node["type"], "assignment")
        self.assertEqual(node["name"], "x")
        self.assertEqual(shape(node["value"]), ("DIVIDE", 100, "x"))

    def test_assignment_associativity(self):
        node = expression("x = y = 5")
        self.assertEqual(node["name"], "x")
        self.assertEqual(node["value"]["name"], "y")
        self.assertEqual(node["value"]["value"]["value"], 5)

    def test_value_conditional_in_declaration(self):
        tree = parse("let result = if x > 0 then 10 else 20;")["statements"][0]["value"]
        self.assertEqual(tree["type"], "conditional")
        self.assertEqual(tree["then_branch"]["value"], 10)
        self.assertEqual(tree["else_branch"]["value"], 20)

    def test_conditional_without_then_from_handout(self):
        nodes = parse('let score = 85;\nif score >= 70\ndisplay(“A+”)\nelse 0;')["statements"]
        tree = nodes[1]["expression"]
        self.assertEqual(tree["condition"]["operator"], "GREATER_EQUAL")
        self.assertEqual(tree["then_branch"]["type"], "display")
        self.assertEqual(tree["then_branch"]["value"]["value"], "A+")
        self.assertEqual(tree["else_branch"]["value"], 0)

    def test_conditional_with_assignment_from_handout(self):
        nodes = parse('let x = 0;\nif x != 0\nthen display(x = 100 / x)\nelse display(25);')["statements"]
        tree = nodes[1]["expression"]
        self.assertEqual(tree["then_branch"]["value"]["type"], "assignment")
        self.assertEqual(tree["else_branch"]["value"]["value"], 25)

    def test_nested_conditionals(self):
        tree = expression("if a then if b then 1 else 2 else 3")
        self.assertEqual(tree["then_branch"]["type"], "conditional")
        self.assertEqual(tree["then_branch"]["else_branch"]["value"], 2)
        self.assertEqual(tree["else_branch"]["value"], 3)
        tree = expression("if a then 1 else if b then 2 else 3")
        self.assertEqual(tree["else_branch"]["type"], "conditional")

    def test_conditional_inside_call_and_display(self):
        tree = parse("display(max(if x > 0 then 1 else 2, 3));")["statements"][0]["value"]
        self.assertEqual(tree["arguments"][0]["type"], "conditional")
        self.assertEqual(tree["arguments"][1]["value"], 3)

    def test_optional_branch_semicolon(self):
        tree = parse("if x then display(1); else display(2);")["statements"][0]["expression"]
        self.assertEqual(tree["then_branch"]["type"], "display")
        self.assertEqual(tree["else_branch"]["type"], "display")

    def test_assignment_and_declaration_branches(self):
        tree = expression("if x then y = 1 else y = 2")
        self.assertEqual(tree["then_branch"]["type"], "assignment")
        self.assertEqual(tree["else_branch"]["type"], "assignment")
        tree = expression("if x then let y = 1 else let y = 2")
        self.assertEqual(tree["then_branch"]["type"], "declaration")

    def test_complete_handout_program(self):
        source = (ROOT / "examples" / "sample.txt").read_text(encoding="utf-8")
        nodes = parse(source)["statements"]
        self.assertEqual(len(nodes), 4)
        self.assertEqual(nodes[2]["value"]["name"], "max")
        self.assertEqual(nodes[3]["expression"]["else_branch"]["value"]["operator"], "MINUS")

    def test_runtime_errors_are_preserved_for_interpreter(self):
        # These are valid syntax. Parsing must not execute code or resolve variables.
        for source in ("let x = 5; let x = 10;", "let x = 5; y = x + 1;",
                       "let x = z + 5;", "display(1 / 0);", "display(sqrt(-1));",
                       "display(max(1));", "display(unknown(1));"):
            with self.subTest(source=source):
                self.assertTrue(parse(source)["statements"])

    def test_syntax_errors(self):
        cases = (
            ("3 + * 5;", "Expected expression after '+'."),
            ("let = 5;", "Expected a variable name after 'let'."),
            ("let x 5;", "Expected '=' after the variable name."),
            ("let x = ;", "Expected expression after '='."),
            ("let x = 5", "Expected ';' after the declaration."),
            ("x = 5", "Expected ';' after the assignment."),
            ("3 + 4", "Expected ';' after the expression."),
            ("3 + 4; else 5;", "got ELSE"),
            ("display 5;", "Expected '(' after 'display'."),
            ("display(5;", "Expected ')' after the display expression."),
            ("display(5) display(6);", "Expected ';' after the display statement."),
            ("display((3 + 4);", "Expected ')' after the display expression."),
            ("display();", "Expected a number"),
            ("f(1 2);", "Expected ',' or ')' after the function argument."),
            ("f(1,);", "Expected an argument after ','."),
            ("f(,1);", "Expected a number"),
            ("f(1;", "Expected ',' or ')' after the function argument."),
            ("1 = 2;", "Invalid assignment target"),
            ("(x + 1) = 2;", "Invalid assignment target"),
            ("if x then 1;", "Expected 'else' after the first branch."),
            ("if x 1 else 2;", "Expected 'then' after the condition."),
            ("if x then else 2;", "got ELSE"),
            ("if x then 1 else ;", "got SEMICOLON"),
            ("display(2 ^);", "Expected expression after '^'."),
            ("display(1 &&);", "Expected expression after '&&'."),
        )
        for source, message in cases:
            with self.subTest(source=source):
                with self.assertRaisesRegex(SyntaxError, re.escape(message)):
                    parse(source)

    def test_syntax_error_line_numbers(self):
        with self.assertRaisesRegex(SyntaxError, r"Error \(line 3\): Expected expression after '\+'."):
            parse("let x = 5;\n// comment\n3 + * 5;")

    def test_lexical_errors_remain_meaningful(self):
        for source in ('display(@);', 'display("unterminated);', 'let x = 5.;'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(SyntaxError, "Error "):
                    parse(source)

    def test_trace_and_quiet_modes(self):
        quiet = io.StringIO()
        with redirect_stdout(quiet):
            expected = parse("let x = 5; display(x);")
        self.assertEqual(quiet.getvalue(), "")
        traced = io.StringIO()
        with redirect_stdout(traced):
            actual = parse("let x = 5; display(x);", trace=True)
        self.assertEqual(actual, expected)
        self.assertIn("[PARSE] Program", traced.getvalue())
        self.assertIn("[PARSE] Declaration", traced.getvalue())
        self.assertIn("[AST]", traced.getvalue())

    def test_cli_sample_and_trace(self):
        for arguments in ([], ["examples/sample.txt"], ["examples/sample.txt", "--trace"]):
            with self.subTest(arguments=arguments):
                result = subprocess.run([sys.executable, "-B", "main.py"] + arguments,
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines()[-1], "Result: 16")
                if "--trace" in arguments:
                    self.assertIn("[TOKEN]", result.stdout)
                    self.assertIn("[PARSE]", result.stdout)
                    self.assertIn("[AST]", result.stdout)
                else:
                    self.assertEqual(result.stdout, "Result: 16\n")

    def test_cli_error_without_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.txt"
            source.write_text("3 + * 5;", encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", "main.py", str(source)],
                                    cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Expected expression after '+'.", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_cli_missing_file(self):
        result = subprocess.run([sys.executable, "-B", "main.py", "__missing_parser_test__.txt"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not found", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
