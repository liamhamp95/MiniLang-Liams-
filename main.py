import sys
from pathlib import Path
from pprint import pprint
from lexer import Lexer
from parser import Parser
 
# runs a MiniLang program from a text file
 
def main():
    # gets the file name and checks for --trace
    args = sys.argv[1:]
    trace = "--trace" in args
    files = [arg for arg in args if arg != "--trace"]
    if not files:
        project_folder = Path(__file__).resolve().parent
        files = [str(project_folder / "examples" / "sample.txt")]
 
    if len(files) != 1:
        print("Usage: python main.py <file.txt> [--trace]")
        sys.exit(1)
 
    filename = files[0]
 
    # reads the MiniLang source code from the file
    try:
        with open(filename, encoding="utf-8") as file:
            source = file.read()
    except FileNotFoundError:
        print(f"Error: File '{filename}' not found.")
        sys.exit(1)
 
    # recognizes tokens, then checks syntax and builds the program tree
    try:
        tokens = Lexer(source, trace=trace).tokenize()
        program = Parser(tokens, trace=trace).parse_program()
    except SyntaxError as error:
        print(error)
        sys.exit(1)
 
    # Show the parsed program until the interpreter is connected.
    # Trace mode already printed the tree along with the parsing steps.
    if not trace:
        pprint(program, sort_dicts=False)
 
    # next steps:
    #   Interpreter(trace=trace).execute(program)
 
 
if __name__ == "__main__":
    main()
