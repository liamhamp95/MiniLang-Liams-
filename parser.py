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
        
    def parse_number(self):
        token = self.current()
        
        if token.token_type != TokenType.NUMBER:
            raise SyntaxError(
                f"Error: Expected a number, got {token.token_type}"
            )
            
        self.advance()
        
        return {"type": "number", "value": token.value}
    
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
        left = self.parse_number()

        while self.current().token_type in (
            TokenType.MULTIPLY,
            TokenType.DIVIDE,
            TokenType.MODULO,
        ):
            operator = self.advance()
            right = self.parse_number()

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

    tokens = Lexer("10 - 3 + 2").tokenize()
    parser = Parser(tokens)

    result = parser.parse_expression()
    pprint(result)      
