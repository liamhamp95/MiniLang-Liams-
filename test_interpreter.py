import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from interpreter import Interpreter, InterpreterError
from lexer import Lexer
from parser import Parser


ROOT = Path(__file__).resolve().parent


class AverageFunctionTests(unittest.TestCase):
    def execute(self, source, trace=False):
        output = []
        runtime = Interpreter(trace=trace, output=output.append)
        program = Parser(Lexer(source).tokenize()).parse_program()
        runtime.execute(program)
        return runtime.environment, output

    def test_average_of_numbers(self):
        for arguments, expected in (("2, 4", 3.0), ("2, 5", 3.5),
                                    ("-8, -2", -5.0), ("-4, 4", 0.0),
                                    ("0, 0", 0.0), ("1.5, 2.5", 2.0)):
            with self.subTest(arguments=arguments):
                environment, output = self.execute('let result = average(' + arguments + ');')
                self.assertEqual(environment["result"], expected)
                self.assertEqual(output, [])

    def test_average_with_variables_and_expressions(self):
        environment, output = self.execute(
            'let x = 10; let y = 20; let result = average(x + 2, y * 2); '
            'result = average(result, 4); display(result);'
        )
        self.assertEqual(environment["result"], 15.0)
        self.assertEqual(output, ["Result: 15.0"])

    def test_nested_calls(self):
        environment, output = self.execute(
            'let result = average(average(2, 4), average(abs(-5), pow(3, 2))); '
            'display(result); display(max(average(2, 4), sqrt(16)));'
        )
        self.assertEqual(environment["result"], 5.0)
        self.assertEqual(output, ["Result: 5.0", "Result: 4.0"])

    def test_exactly_two_arguments_required(self):
        for arguments, count in (("", 0), ("1", 1), ("1, 2, 3", 3)):
            with self.subTest(arguments=arguments):
                with self.assertRaises(InterpreterError) as caught:
                    self.execute('display(average(' + arguments + '));')
                self.assertEqual(str(caught.exception),
                                 f"Runtime error: function 'average' expects 2 argument(s), got {count}.")

    def test_non_numeric_arguments_rejected(self):
        for arguments in ('"hello", 2', '2, "hello"', '1 == 1, 2', '2, 1 == 1'):
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(InterpreterError, "function 'average' requires a number"):
                    self.execute('display(average(' + arguments + '));')

    def test_argument_errors_propagate(self):
        with self.assertRaisesRegex(InterpreterError, "division by zero"):
            self.execute('display(average(1 / 0, 2));')
        with self.assertRaisesRegex(InterpreterError, "undefined variable 'missing'"):
            self.execute('display(average(missing, 2));')

    def test_average_trace(self):
        _, output = self.execute('display(average(2, 4));', trace=True)
        self.assertEqual(output, ["[RUN] Call average(2, 4) = 3.0", "Result: 3.0"])

    def test_existing_functions_still_work(self):
        _, output = self.execute(
            'display(abs(-12)); display(sqrt(9)); display(min(2, 4)); '
            'display(max(2, 4)); display(pow(2, 4));'
        )
        self.assertEqual(output, ["Result: 12", "Result: 3.0", "Result: 2", "Result: 4", "Result: 16"])

    def test_example_through_main(self):
        result = subprocess.run([sys.executable, "-B", "main.py", "examples/average.txt"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["Result: 15.0", "Result: 3.5", "Result: 9.0"])

    def test_invalid_call_through_main(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid_average.txt"
            source.write_text('display(average(1));', encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", "main.py", str(source)],
                                    cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("function 'average' expects 2 argument(s), got 1.", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)


class MinMaxFunctionTests(unittest.TestCase):
    def execute(self, source):
        output = []
        program = Parser(Lexer(source).tokenize()).parse_program()
        Interpreter(output=output.append).execute(program)
        return output

    def test_valid_numeric_calls(self):
        output = self.execute(
            'display(min(2, 4)); display(max(2, 4)); '
            'display(min(-5, 1.5)); display(max(-5, 1.5)); '
            'display(min(3, 3)); display(max(average(2, 4), min(8, 10)));'
        )
        self.assertEqual(output, ["Result: 2", "Result: 4", "Result: -5", "Result: 1.5", "Result: 3", "Result: 8"])

    def test_exactly_two_arguments_required(self):
        for function in ("min", "max"):
            for arguments, count in (("", 0), ("1", 1), ("1, 2, 3", 3)):
                with self.subTest(function=function, arguments=arguments):
                    with self.assertRaises(InterpreterError) as caught:
                        self.execute(f'display({function}({arguments}));')
                    self.assertEqual(
                        str(caught.exception),
                        f"Runtime error: function '{function}' expects 2 argument(s), got {count}."
                    )

    def test_non_numeric_arguments_rejected(self):
        for function in ("min", "max"):
            for arguments in ('"hello", 2', '2, "hello"', '1 == 1, 2', '2, 1 == 1'):
                with self.subTest(function=function, arguments=arguments):
                    with self.assertRaisesRegex(
                        InterpreterError, f"function '{function}' requires a number"
                    ):
                        self.execute(f'display({function}({arguments}));')

    def test_invalid_calls_through_main(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid_min_max.txt"
            for function in ("min", "max"):
                for arguments, count in (("", 0), ("1", 1), ("1, 2, 3", 3)):
                    with self.subTest(function=function, arguments=arguments):
                        source.write_text(f'display({function}({arguments}));', encoding="utf-8")
                        result = subprocess.run(
                            [sys.executable, "-B", "main.py", str(source)],
                            cwd=ROOT, capture_output=True, text=True
                        )
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(
                            f"function '{function}' expects 2 argument(s), got {count}.",
                            result.stdout
                        )
                        self.assertNotIn("Traceback", result.stdout + result.stderr)


class DisplayOutputTests(unittest.TestCase):
    def test_assignment_output_examples(self):
        output = []
        source = (
            'display(3 + 4 * 2); display(2 ^ 3 ^ 2); '
            'display(-5); display(2.5); display("Hello"); display(""); '
            'display(10 > 5 && 3 < 4); display(!(5 == 5)); '
            'if 1 then display("chosen") else display("skipped");'
        )
        program = Parser(Lexer(source).tokenize()).parse_program()
        Interpreter(output=output.append).execute(program)
        self.assertEqual(output, [
            "Result: 11", "Result: 512", "Result: -5", "Result: 2.5",
            "Result: Hello", "Result: ", "Result: true", "Result: false",
            "Result: chosen",
        ])


class TraceModeTests(unittest.TestCase):
    def execute(self, source, trace=True):
        output = []
        runtime = Interpreter(trace=trace, output=output.append)
        runtime.execute(Parser(Lexer(source).tokenize()).parse_program())
        return runtime.environment, output

    def test_arithmetic_evaluation_order(self):
        _, output = self.execute('display(3 + 4 * 2); display(2 ^ 3 ^ 2);')
        self.assertEqual(output, [
            "[RUN] Evaluate 4 * 2 = 8",
            "[RUN] Evaluate 3 + 8 = 11",
            "Result: 11",
            "[RUN] Evaluate 3 ^ 2 = 9",
            "[RUN] Evaluate 2 ^ 9 = 512",
            "Result: 512",
        ])

    def test_unary_and_arithmetic_operators(self):
        cases = (
            ("+5", "Evaluate +5 = 5"),
            ("-5", "Evaluate -5 = -5"),
            ("!0", "Evaluate !0 = true"),
            ("5 - 2", "Evaluate 5 - 2 = 3"),
            ("5 / 2", "Evaluate 5 / 2 = 2.5"),
            ("5 % 2", "Evaluate 5 % 2 = 1"),
            ('"Hello" + "world"', "Evaluate Hello + world = Helloworld"),
        )
        for expression, message in cases:
            with self.subTest(expression=expression):
                _, output = self.execute(f'display({expression});')
                self.assertIn("[RUN] " + message, output)

    def test_comparison_operations(self):
        for symbol in ("<", "<=", ">", ">=", "==", "!="):
            with self.subTest(symbol=symbol):
                _, output = self.execute(f'display(1 {symbol} 2);')
                result = "true" if symbol in ("<", "<=", "!=") else "false"
                self.assertEqual(output, [
                    f"[RUN] Evaluate 1 {symbol} 2 = {result}",
                    f"Result: {result}",
                ])

    def test_short_circuit_skips_right_operand(self):
        environment, output = self.execute(
            'let x = 0; display(0 && (x = 1)); display(1 || (x = 2)); '
            'display(0 && 1 / 0); display(1 || 1 / 0);'
        )
        self.assertEqual(environment["x"], 0)
        self.assertEqual(output.count(
            "[RUN] Short-circuit 0 && ... = false; skip right operand"), 2)
        self.assertEqual(output.count(
            "[RUN] Short-circuit 1 || ... = true; skip right operand"), 2)
        self.assertFalse(any("Assign x" in line for line in output))

    def test_logical_evaluation_when_needed(self):
        environment, output = self.execute(
            'let x = 0; display(1 && (x = 2)); display(0 || (x = 3));'
        )
        self.assertEqual(environment["x"], 3)
        self.assertEqual(output, [
            "[RUN] Declare x = 0",
            "[RUN] Assign x = 2",
            "[RUN] Evaluate 1 && 2 = true",
            "Result: true",
            "[RUN] Assign x = 3",
            "[RUN] Evaluate 0 || 3 = true",
            "Result: true",
        ])

    def test_conditional_choices_skip_unselected_branch(self):
        _, output = self.execute(
            'if 5 > 3 then display("yes") else display(1 / 0); '
            'if 5 < 3 then display(1 / 0) else display("no");'
        )
        self.assertEqual(output, [
            "[RUN] Evaluate 5 > 3 = true",
            "[RUN] Condition true; choose then branch",
            "Result: yes",
            "[RUN] Evaluate 5 < 3 = false",
            "[RUN] Condition false; choose else branch",
            "Result: no",
        ])

    def test_trace_preserves_results_and_state(self):
        source = (
            'let x = 3 + 4; let y = average(x, pow(2, 3)); x = x * 2; '
            'display(x); display(y); display(x > y && y != 0); '
            'let choice = if x > 10 then max(x, y) else 1 / 0; display(choice);'
        )
        quiet_environment, quiet_output = self.execute(source, trace=False)
        trace_environment, trace_output = self.execute(source, trace=True)
        self.assertEqual(quiet_environment, trace_environment)
        self.assertEqual(quiet_output, ["Result: 14", "Result: 7.5", "Result: true", "Result: 14"])
        self.assertEqual(quiet_output, [line for line in trace_output if line.startswith("Result:")])
        self.assertTrue(any(line.startswith("[RUN] Read x =") for line in trace_output))
        self.assertTrue(any(line.startswith("[RUN] Call average") for line in trace_output))

    def test_errors_unchanged_by_trace(self):
        for source in ('display(1 / 0);', 'display(missing);',
                       'display(sqrt(-1));', 'display("text" + 1);'):
            with self.subTest(source=source):
                errors = []
                for trace in (False, True):
                    with self.assertRaises(InterpreterError) as caught:
                        self.execute(source, trace=trace)
                    errors.append(str(caught.exception))
                self.assertEqual(errors[0], errors[1])

    def test_cli_trace_contains_runtime_steps(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "trace_program.txt"
            source.write_text('display(3 + 4 * 2);', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", "main.py", str(source), "--trace"],
                cwd=ROOT, capture_output=True, text=True
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        for marker in ("[TOKEN]", "[PARSE]", "[AST]",
                       "[RUN] Evaluate 4 * 2 = 8", "[RUN] Evaluate 3 + 8 = 11"):
            self.assertIn(marker, result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "Result: 11")


class ConditionalAssignmentTests(unittest.TestCase):
    def execute(self, source, trace=False):
        output = []
        runtime = Interpreter(trace=trace, output=output.append)
        runtime.execute(Parser(Lexer(source).tokenize()).parse_program())
        return runtime.environment, output

    def test_assignment_branches_return_assigned_value(self):
        for condition, expected in ((1, 10), (0, 20)):
            for trace in (False, True):
                with self.subTest(condition=condition, trace=trace):
                    environment, output = self.execute(
                        f'let x = 0; let result = if {condition} then x = 10 else x = 20; '
                        'display(result);', trace=trace
                    )
                    self.assertEqual(environment, {"x": expected, "result": expected})
                    self.assertEqual(output[-1], f"Result: {expected}")

    def test_selected_assignment_runs_exactly_once(self):
        for condition, expected in ((1, 1), (0, 10)):
            with self.subTest(condition=condition):
                environment, output = self.execute(
                    f'let x = 0; let result = if {condition} then x = x + 1 else x = x + 10; '
                    'display(result);', trace=True
                )
                self.assertEqual(environment, {"x": expected, "result": expected})
                self.assertEqual(output[-1], f"Result: {expected}")
                self.assertEqual(sum(line.startswith("[RUN] Assign x =") for line in output), 1)

    def test_nested_conditional_assignment_used_in_function(self):
        environment, output = self.execute(
            'let x = 0; let y = 0; '
            'let result = average(if 1 then if 0 then x = 99 else y = x = 10 else missing, 4); '
            'display(result);'
        )
        self.assertEqual(environment, {"x": 10, "y": 10, "result": 7.0})
        self.assertEqual(output, ["Result: 7.0"])


if __name__ == "__main__":
    unittest.main()
