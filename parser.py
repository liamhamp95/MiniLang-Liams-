from pprint import pformat

from minilang_tokens import TokenType


class Parser:
    def __init__(self, tokens, trace=False):
        if not tokens or tokens[-1].token_type != TokenType.EOF:
            raise ValueError("Parser requires a token list ending in EOF.")
        self.tokens = tokens
        self.position = 0
        self.trace = trace

    def current(self):
        return self.tokens[self.position]

    def peek(self):
        return self.tokens[min(self.position + 1, len(self.tokens) - 1)]

    def log(self, message):
        if self.trace:
            print(f"[PARSE] {message}")

    def error(self, message, token=None):
        if token is None:
            token = self.current()
        line = getattr(token, "line", 1)
        raise SyntaxError(f"Error (line {line}): {message}")

    def advance(self):
        token = self.current()
        self.log(f"Consume {token.token_type} {token.value!r}")
        if token.token_type != TokenType.EOF:
            self.position += 1
        return token

    def expect(self, token_type, message):
        if self.current().token_type != token_type:
            self.error(message)
        return self.advance()

    # A program is a list of statements. Reading to EOF catches leftover tokens.
    def parse_program(self):
        self.log("Program")
        statements = []
        while self.current().token_type != TokenType.EOF:
            statements.append(self.parse_statement())
        program = {"type": "program", "statements": statements}
        if self.trace:
            print("[AST] " + pformat(program, sort_dicts=False))
        return program

    def parse_statement(self):
        self.log("Statement")
        token_type = self.current().token_type
        if token_type == TokenType.LET:
            return self.parse_declaration()
        if token_type == TokenType.DISPLAY:
            return self.parse_display()
        if token_type == TokenType.IDENTIFIER and self.peek().token_type == TokenType.ASSIGN:
            return self.parse_assignment()

        # Includes bare expressions and if/then/else expressions.
        expression = self.parse_expression()
        self.expect(TokenType.SEMICOLON, "Expected ';' after the expression.")
        return {"type": "expression_statement", "expression": expression}

    def parse_declaration(self, terminated=True):
        self.log("Declaration")
        self.expect(TokenType.LET, "Expected 'let'.")
        name = self.expect(TokenType.IDENTIFIER, "Expected a variable name after 'let'.")
        self.expect(TokenType.ASSIGN, "Expected '=' after the variable name.")
        value = self.parse_expression()
        if terminated:
            self.expect(TokenType.SEMICOLON, "Expected ';' after the declaration.")
        return {"type": "declaration", "name": name.value, "value": value}

    def parse_assignment(self):
        self.log("Assignment statement")
        name = self.expect(TokenType.IDENTIFIER, "Expected a variable name.")
        self.expect(TokenType.ASSIGN, "Expected '=' after the variable name.")
        value = self.parse_expression()
        self.expect(TokenType.SEMICOLON, "Expected ';' after the assignment.")
        return {"type": "assignment", "name": name.value, "value": value}

    def parse_display(self, terminated=True):
        self.log("Display")
        self.expect(TokenType.DISPLAY, "Expected 'display'.")
        self.expect(TokenType.LEFT_PAREN, "Expected '(' after 'display'.")
        value = self.parse_expression()
        self.expect(TokenType.RIGHT_PAREN, "Expected ')' after the display expression.")
        # The handout omits the semicolon on its final display("Hello").
        # Other standalone displays need ';'; conditional branches use their delimiter.
        if terminated and self.current().token_type != TokenType.EOF:
            self.expect(TokenType.SEMICOLON, "Expected ';' after the display statement.")
        return {"type": "display", "value": value}

    def parse_conditional(self):
        self.log("Conditional")
        self.expect(TokenType.IF, "Expected 'if'.")
        condition = self.parse_expression()
        if self.current().token_type == TokenType.THEN:
            self.advance()
        elif self.current().token_type != TokenType.DISPLAY:
            # Also accept the handout's: if score >= 70 display("A+") else 0;
            self.error("Expected 'then' after the condition.")

        then_branch = self.parse_branch()
        # Accept both 'then display(x) else ...' and 'then display(x); else ...'.
        if (self.current().token_type == TokenType.SEMICOLON
                and self.peek().token_type == TokenType.ELSE):
            self.advance()
        self.expect(TokenType.ELSE, "Expected 'else' after the first branch.")
        else_branch = self.parse_branch()
        return {
            "type": "conditional",
            "condition": condition,
            "then_branch": then_branch,
            "else_branch": else_branch,
        }

    def parse_branch(self):
        # Branches can produce a value, display a value, or update/declare a variable.
        # The enclosing conditional/statement handles 'else' and the final ';'.
        if self.current().token_type == TokenType.DISPLAY:
            return self.parse_display(terminated=False)
        if self.current().token_type == TokenType.LET:
            return self.parse_declaration(terminated=False)
        return self.parse_expression()

    # Precedence, from lowest to highest:
    # assignment, ||, &&, equality, comparison, +/-, */%, unary, power, primary.
    def parse_expression(self):
        self.log("Expression")
        left = self.parse_or()
        if self.current().token_type == TokenType.ASSIGN:
            if left["type"] != "variable":
                self.error("Invalid assignment target; expected a variable name.")
            self.advance()
            # Right recursion permits x = y = 5 and the handout's display(x = ...).
            value = self.parse_expression()
            return {"type": "assignment", "name": left["name"], "value": value}
        return left

    def parse_or(self):
        left = self.parse_and()
        while self.current().token_type == TokenType.OR:
            operator = self.advance()
            right = self.parse_and()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_and(self):
        left = self.parse_equality()
        while self.current().token_type == TokenType.AND:
            operator = self.advance()
            right = self.parse_equality()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_equality(self):
        left = self.parse_comparison()
        while self.current().token_type in (TokenType.EQUAL, TokenType.NOT_EQUAL):
            operator = self.advance()
            right = self.parse_comparison()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_comparison(self):
        left = self.parse_additive()
        while self.current().token_type in (
            TokenType.LESS, TokenType.LESS_EQUAL,
            TokenType.GREATER, TokenType.GREATER_EQUAL,
        ):
            operator = self.advance()
            right = self.parse_additive()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_additive(self):
        left = self.parse_term()
        while self.current().token_type in (TokenType.PLUS, TokenType.MINUS):
            operator = self.advance()
            right = self.parse_term()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_term(self):
        left = self.parse_unary()
        while self.current().token_type in (
            TokenType.MULTIPLY, TokenType.DIVIDE, TokenType.MODULO,
        ):
            operator = self.advance()
            right = self.parse_unary()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_unary(self):
        if self.current().token_type in (TokenType.PLUS, TokenType.MINUS, TokenType.NOT):
            operator = self.advance()
            operand = self.parse_unary()
            return {"type": "unary", "operator": operator.token_type, "operand": operand}
        return self.parse_power()

    def parse_power(self):
        left = self.parse_primary()
        if self.current().token_type == TokenType.POWER:
            operator = self.advance()
            # Right recursion groups 2 ^ 3 ^ 2 as 2 ^ (3 ^ 2).
            # Calling unary also permits 2 ^ -3. Power binds before unary minus.
            right = self.parse_unary()
            left = {"type": "binary", "operator": operator.token_type,
                    "left": left, "right": right}
        return left

    def parse_primary(self):
        token = self.current()
        if token.token_type == TokenType.NUMBER:
            self.advance()
            return {"type": "number", "value": token.value}
        if token.token_type == TokenType.STRING:
            self.advance()
            return {"type": "string", "value": token.value}
        if token.token_type == TokenType.IDENTIFIER:
            self.advance()
            if self.current().token_type == TokenType.LEFT_PAREN:
                return self.parse_call(token.value)
            return {"type": "variable", "name": token.value}
        if token.token_type == TokenType.LEFT_PAREN:
            self.advance()
            expression = self.parse_expression()
            self.expect(TokenType.RIGHT_PAREN, "Expected ')' after the expression.")
            return expression
        if token.token_type == TokenType.IF:
            return self.parse_conditional()

        # Make errors such as '3 + * 5' explain what was missing after the operator.
        if self.position > 0:
            previous = self.tokens[self.position - 1]
            if previous.token_type in (
                TokenType.PLUS, TokenType.MINUS, TokenType.MULTIPLY,
                TokenType.DIVIDE, TokenType.MODULO, TokenType.POWER,
                TokenType.LESS, TokenType.LESS_EQUAL, TokenType.GREATER,
                TokenType.GREATER_EQUAL, TokenType.EQUAL, TokenType.NOT_EQUAL,
                TokenType.AND, TokenType.OR, TokenType.NOT, TokenType.ASSIGN,
            ):
                self.error(f"Expected expression after '{previous.value}'.")
        self.error(f"Expected a number, string, variable, function call, '(' or 'if'; got {token.token_type}.")

    def parse_call(self, name):
        self.log(f"Function call: {name}")
        self.expect(TokenType.LEFT_PAREN, "Expected '(' after the function name.")
        arguments = []
        if self.current().token_type != TokenType.RIGHT_PAREN:
            arguments.append(self.parse_expression())
            while self.current().token_type == TokenType.COMMA:
                self.advance()
                if self.current().token_type == TokenType.RIGHT_PAREN:
                    self.error("Expected an argument after ','.")
                arguments.append(self.parse_expression())
        self.expect(TokenType.RIGHT_PAREN, "Expected ',' or ')' after the function argument.")
        return {"type": "call", "name": name, "arguments": arguments}


if __name__ == "__main__":
    from lexer import Lexer

    source = 'let x = 5; x = x + 2; display(x);'
    program = Parser(Lexer(source).tokenize()).parse_program()
    print(pformat(program, sort_dicts=False))
