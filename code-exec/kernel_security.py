import ast
import sys
from importlib.util import find_spec


class KernelSecurity:
    """Security layer for controlling kernel execution environment"""

    def __init__(self):
        self.allowed_modules = {
            "numpy",
            "pandas",
            "matplotlib",
            "seaborn",
            "sklearn",
            "math",
            "statistics",
            "datetime",
            "io",
            "base64",
            "typing",
            "dataclasses",
            "uuid",
            "aiohttp",
            "asyncio",
            "json"
        }
        self.blocked_modules = {"os", "subprocess", "sys", "socket", "shutil", "builtins"}
        self.blocked_identifiers = {"eval", "exec", "__import__", "open", "compile", "globals", "locals", "input"}

    def check_code(self, code):
        """Analyze code for potential security issues using AST"""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return

        for node in ast.walk(tree):
            # Check for imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self._check_module(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    self._check_module(node.module)

            # Check for prohibited identifiers (functions or variables)
            # This covers function calls like eval(...) and aliasing like e = eval
            elif isinstance(node, ast.Name):
                if node.id in self.blocked_identifiers:
                     raise SecurityError(f"Identifier '{node.id}' is prohibited")

    def _check_module(self, module_name):
        base_module = module_name.split(".")[0]
        if base_module in self.blocked_modules:
            raise SecurityError(f"Module {base_module} is not allowed")

        if base_module not in self.allowed_modules:
             # Check if it is a standard library module that we didn't explicitly block or allow
             if not self._is_stdlib_module(base_module):
                 raise SecurityError(f"Module {base_module} is not whitelisted")

    def _is_stdlib_module(self, module_name):
        """Check if a module is part of Python's standard library"""
        try:
            spec = find_spec(module_name)
        except ImportError:
            return False

        if spec is None:
            # It might be a builtin module
            if module_name in sys.builtin_module_names:
                return True
            return False

        # If it has no origin, it might be a namespace package or builtin
        if spec.origin is None:
             return False

        return "site-packages" not in str(spec.origin) and "dist-packages" not in str(spec.origin)


class SecurityError(Exception):
    pass
