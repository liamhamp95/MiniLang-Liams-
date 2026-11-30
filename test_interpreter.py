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
        self.assertEqual(output, ["15.0"])

    def test_nested_calls(self):
        environment, output = self.execute(
            'let result = average(average(2, 4), average(abs(-5), pow(3, 2))); '
            'display(result); display(max(average(2, 4), sqrt(16)));'
        )
        self.assertEqual(environment["result"], 5.0)
        self.assertEqual(output, ["5.0", "4.0"])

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
        self.assertEqual(output, ["[RUN] Call average(2, 4) = 3.0", "3.0"])

    def test_existing_functions_still_work(self):
        _, output = self.execute(
            'display(abs(-12)); display(sqrt(9)); display(min(2, 4)); '
            'display(max(2, 4)); display(pow(2, 4));'
        )
        self.assertEqual(output, ["12", "3.0", "2", "4", "16"])

    def test_example_through_main(self):
        result = subprocess.run([sys.executable, "-B", "main.py", "examples/average.txt"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["15.0", "3.5", "9.0"])

    def test_invalid_call_through_main(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid_average.txt"
            source.write_text('display(average(1));', encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", "main.py", str(source)],
                                    cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("function 'average' expects 2 argument(s), got 1.", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
