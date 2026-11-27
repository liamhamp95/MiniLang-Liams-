from minilang_tokens import TokenType

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.position = 0
        
    def current(self):
        return self.tokens[self.position]
        
    def advance(self):
        token = self.current()
            
        if token.token_type != TokenType.EOF:
            self.position += 1
                
        return token
        
    def parse_primary(self):
        token = self.current()

        if token.token_type == TokenType.NUMBER:
            self.advance()
            return {"type": "number", "value": token.value}

        if token.token_type == TokenType.IDENTIFIER:
            self.advance()
            return {"type": "variable", "name": token.value}

        if token.token_type == TokenType.LEFT_PAREN:
            self.advance()  # Skip (

            expression = self.parse_expression()

            if self.current().token_type != TokenType.RIGHT_PAREN:
                raise SyntaxError("Error: Expected ')'.")

            self.advance()  # Skip )
            return expression

        raise SyntaxError(
            f"Error: Expected a number, variable name, or '(', got {token.token_type}."
        )
    
    def parse_expression(self):
        left = self.parse_term()
        
        while self.current().token_type in (
            TokenType.PLUS,
            TokenType.MINUS,
            ):
            operator = self.advance()
            right = self.parse_term()
            
            left = {
                "type": "binary",
                "operator": operator.token_type,
                "left": left,
                "right": right,
            }
        return left
    
    def parse_term(self):
        left = self.parse_unary()

        while self.current().token_type in (
            TokenType.MULTIPLY,
            TokenType.DIVIDE,
            TokenType.MODULO,
        ):
            operator = self.advance()
            right = self.parse_unary()

            left = {
                "type": "binary",
                "operator": operator.token_type,
                "left": left,
                "right": right,
            }

        return left
    
    def parse_unary(self):
        if self.current().token_type in (
            TokenType.PLUS,
            TokenType.MINUS,
        ):
            operator = self.advance()
            operand = self.parse_unary()

            return {
                "type": "unary",
                "operator": operator.token_type,
                "operand": operand,
            }

        return self.parse_power()
    
    def parse_power(self):
        left = self.parse_primary()

        if self.current().token_type == TokenType.POWER:
            operator = self.advance()
            right = self.parse_unary()

            left = {
                "type": "binary",
                "operator": operator.token_type,
                "left": left,
                "right": right,
            }

        return left
 
if __name__ == "__main__":
    from lexer import Lexer
    from pprint import pprint

    tokens = Lexer("2 ^ 3 ^ 2").tokenize()
    parser = Parser(tokens)

    result = parser.parse_expression()
    pprint(result)      
