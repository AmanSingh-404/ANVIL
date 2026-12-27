import ast
import operator

from core.tool_base import Tool

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.left), _evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.operand))
    raise ValueError("Unsupported expression.")


class CalculatorTool(Tool):
    name = "calculator"
    description = "Evaluates a basic arithmetic expression using + - * / //, e.g. '12 * (3 + 4)'."
    input_schema = {
        "expression": {"type": "string", "description": "A math expression to evaluate"}
    }

    def run(self, **kwargs) -> dict:
        expression = str(kwargs.get("expression", ""))
        if len(expression) > 200:
            return {"success": False, "error": "Expression is too long."}
        try:
            return {"success": True, "output": _evaluate(ast.parse(expression, mode="eval").body)}
        except Exception as e:
            return {"success": False, "error": str(e)}