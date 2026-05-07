import pandas as pd
import ast
from typing import Any, Tuple, Optional
import numpy as np

class SecurityNodeVisitor(ast.NodeVisitor):
    def visit_Import(self, node):
        raise ValueError("Import statements are not allowed.")
    
    def visit_ImportFrom(self, node):
        raise ValueError("Import statements are not allowed.")
        
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name):
            forbidden_funcs = {'eval', 'exec', 'open', '__import__', 'globals', 'locals', 'getattr', 'setattr', 'delattr', 'hasattr', 'compile'}
            if node.func.id in forbidden_funcs:
                raise ValueError(f"Function '{node.func.id}' is not allowed.")
        self.generic_visit(node)

def sanitize_for_json(obj: Any) -> Any:
    """Recursively converts pandas/numpy objects to standard Python types for JSON."""
    if isinstance(obj, pd.DataFrame):
        obj = obj.replace({np.nan: None})
        return [sanitize_for_json(record) for record in obj.to_dict(orient="records")]
    if isinstance(obj, pd.Series):
        obj = obj.replace({np.nan: None})
        return [sanitize_for_json(item) for item in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [sanitize_for_json(item) for item in obj]
    if isinstance(obj, np.ndarray):
        return [sanitize_for_json(item) for item in obj.tolist()]
    if hasattr(obj, "item") and callable(getattr(obj, "item")):
        try:
            # size > 1 item() throws error
            if hasattr(obj, "size") and obj.size > 1:
                return [sanitize_for_json(item) for item in obj.tolist()]
            return obj.item()
        except Exception:
            pass
    if pd.isna(obj):
        return None
    return obj

def execute_pandas_code(df: pd.DataFrame, code: str) -> Tuple[Any, str]:
    try:
        # Parse and validate the code
        tree = ast.parse(code)
        visitor = SecurityNodeVisitor()
        visitor.visit(tree)
    except SyntaxError as e:
        return None, f"Syntax Error in generated code: {str(e)}"
    except ValueError as ve:
        return None, str(ve)
        
    # Operate on a copy to prevent corrupting the original df on error
    safe_df = df.copy()
    # Inject pd and np directly so generated code can use them freely
    # (no import statements needed or allowed in generated code)
    local_env = {"df": safe_df, "pd": pd, "np": np}
    
    try:
        # Execute the code with a safe whitelist of built-ins.
        # Empty __builtins__ breaks pandas code that uses str/int/float/etc.
        _safe_builtins = {
            "str": str, "int": int, "float": float, "bool": bool,
            "list": list, "dict": dict, "tuple": tuple, "set": set,
            "len": len, "range": range, "print": print,
            "isinstance": isinstance, "type": type,
            "abs": abs, "round": round,
            "min": min, "max": max, "sum": sum,
            "enumerate": enumerate, "zip": zip,
            "map": map, "filter": filter,
            "sorted": sorted, "reversed": reversed,
            "any": any, "all": all,
            "None": None, "True": True, "False": False,
        }
        exec(code, {"__builtins__": _safe_builtins}, local_env)
        
        if "result" not in local_env:
            raise ValueError("The generated code did not define a 'result' variable.")
            
        result = local_env["result"]
        
        # Convert pandas/numpy objects for JSON serialization safely
        result = sanitize_for_json(result)
            
        return result, None
    except Exception as e:
        return None, f"Execution error: {str(e)}"

def detect_simple_query(df: pd.DataFrame, norm_query: str) -> Tuple[Any, Optional[str]]:
    """
    Attempts to execute very simple queries (sum, mean, count, min, max) without LLM.
    Returns (result, code_string) if successful, otherwise (None, None).
    """
    words = norm_query.split()
    operations = {
        "average": "mean", "mean": "mean",
        "sum": "sum", "total": "sum",
        "count": "count", "max": "max",
        "maximum": "max", "min": "min", "minimum": "min",
        "unique": "nunique"
    }
    
    op = next((operations[w] for w in words if w in operations), None)
    # Special case: "total unique" -> "nunique"
    if "unique" in words:
        op = "nunique"

    # SAFETY: If the query contains filtering keywords, fallback to LLM
    filter_keywords = {"whose", "where", "is", "equal", "to", "for", "with", "only"}
    if any(w in filter_keywords for w in words):
        return None, None

    if not op:
        return None, None
        
    lower_cols = {str(c).lower(): c for c in df.columns}
    target_col = None
    
    # Check exact word matches
    for w in words:
        if w in lower_cols:
            target_col = lower_cols[w]
            break
            
    # Check substring matches
    if not target_col:
        for c_lower, c_orig in lower_cols.items():
            if c_lower in norm_query:
                target_col = c_orig
                break
                
    if target_col and op:
        try:
            # SAFETY: Only perform numeric operations on numeric columns
            is_numeric = pd.api.types.is_numeric_dtype(df[target_col])
            if op in ["mean", "sum"] and not is_numeric:
                return None, None # Fallback to LLM for non-numeric sum/mean
                
            if op == "mean": res = df[target_col].mean()
            elif op == "sum": res = df[target_col].sum()
            elif op == "count": res = df[target_col].count()
            elif op == "max": res = df[target_col].max()
            elif op == "min": res = df[target_col].min()
            elif op == "nunique": res = df[target_col].nunique()
                
            code_str = f"result = df['{target_col}'].{op}()"
            
            res = sanitize_for_json(res)
                
            return res, code_str
        except Exception:
            return None, None
            
    return None, None

def generate_local_explanation(answer: Any) -> str:
    """Generates a simple, local human-readable response without LLM calls."""
    if answer is None or (isinstance(answer, list) and len(answer) == 0):
        return "No matching records were found for your request."
    if isinstance(answer, (list, dict)):
        return "I found the following data: {{result}}"
    return "The result is: {{result}}"
