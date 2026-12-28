import random

import libcst as cst

from .python_transformer import ParentAwareTransformer, PythonTransformerBase


class FunctionClassRenamer(PythonTransformerBase):
    def __init__(self):
        super().__init__()
        self.name_mapping: dict[str, str] = {}
        self.reserved_names = {
            # Python keywords
            "False",
            "None",
            "True",
            "__peg_parser__",
            "and",
            "as",
            "assert",
            "async",
            "await",
            "break",
            "class",
            "continue",
            "def",
            "del",
            "elif",
            "else",
            "except",
            "finally",
            "for",
            "from",
            "global",
            "if",
            "import",
            "in",
            "is",
            "lambda",
            "nonlocal",
            "not",
            "or",
            "pass",
            "raise",
            "return",
            "try",
            "while",
            "with",
            "yield",
            # Built-in functions
            "abs",
            "all",
            "any",
            "bin",
            "bool",
            "chr",
            "dict",
            "dir",
            "enumerate",
            "eval",
            "exec",
            "filter",
            "float",
            "format",
            "hash",
            "help",
            "hex",
            "id",
            "input",
            "int",
            "isinstance",
            "issubclass",
            "iter",
            "len",
            "list",
            "locals",
            "map",
            "max",
            "min",
            "next",
            "object",
            "oct",
            "open",
            "ord",
            "pow",
            "print",
            "range",
            "repr",
            "reversed",
            "round",
            "set",
            "slice",
            "sorted",
            "str",
            "sum",
            "super",
            "tuple",
            "type",
            "vars",
            "zip",
            "exit",
            # Common module names
            "math",
            "os",
            "sys",
            "re",
            "json",
            "time",
            "datetime",
            "random",
            "itertools",
            "collections",
            # Special methods that shouldn't be renamed
            "__init__",
            "__str__",
            "__repr__",
            "__len__",
            "__getitem__",
            "__setitem__",
            "__delitem__",
            "__iter__",
            "__next__",
            "__call__",
            "__enter__",
            "__exit__",
            "__new__",
            "__del__",
            "__add__",
            "__sub__",
            "__mul__",
            "__div__",
            "__truediv__",
            "__floordiv__",
            "__mod__",
            "__pow__",
            "__and__",
            "__or__",
            "__xor__",
            "__lshift__",
            "__rshift__",
            "__invert__",
            "__lt__",
            "__le__",
            "__eq__",
            "__ne__",
            "__gt__",
            "__ge__",
            "__hash__",
            "__bool__",
            # Preserve main function
            # Preserving names used in other methods
            "my_trojan_virus",
            "my_decode_string",
            "my_Unique_search",
            "stop_running",
        }

    def rename_function_class_name(
        self, code: str, identifier: str = "", new_name: str = ""
    ) -> str:
        self.name_mapping.clear()
        tree = self.parse_code(code)

        # If identifier is specified, only rename that specific name
        if identifier:
            target_name = (
                new_name
                if new_name
                else self._generate_variable_name(tree, code, is_function_name=True)
            )
            return self._rename_specific_name(tree, code, identifier, target_name)
        else:
            # Rename all functions, classes, and methods
            return self._rename_all_names(tree, code)

    def _rename_specific_name(
        self, tree: cst.Module, code: str, identifier: str, new_name: str
    ) -> str:
        # Validate new_name
        if not new_name or not new_name.strip() or not new_name.isidentifier():
            counter = random.randint(1000, 9999)
            new_name = f"func_{counter}"
            while not new_name.isidentifier() or self._check_duplicate_names(
                tree, code, new_name
            ):
                counter = random.randint(1000, 9999)
                new_name = f"func_{counter}"

        # Create a mapping for just this name
        self.name_mapping = {identifier: new_name}

        # Create and apply transformer
        transformer = FunctionClassNameTransformer(
            self.name_mapping, self.reserved_names
        )
        modified_tree = tree.visit(transformer)

        return modified_tree.code

    def _rename_all_names(self, tree: cst.Module, code: str) -> str:
        # Step 1: Collect all renameable names
        names = self._collect_renameable_names(tree)

        # Step 2: Generate unique names for each
        for name in names:
            if name not in self.name_mapping and name not in self.reserved_names:
                new_name = self._generate_variable_name(
                    tree, code, is_function_name=True
                )
                # Ensure we have a valid name
                if new_name and new_name.strip() and new_name.isidentifier():
                    self.name_mapping[name] = new_name
                else:
                    # Fallback name generation
                    counter = random.randint(1000, 9999)
                    fallback_name = f"func_{counter}"
                    while (
                        not fallback_name.isidentifier()
                        or self._check_duplicate_names(tree, code, fallback_name)
                    ):
                        counter = random.randint(1000, 9999)
                        fallback_name = f"func_{counter}"
                    self.name_mapping[name] = fallback_name

        # Step 3: Apply transformations using CST
        transformer = FunctionClassNameTransformer(
            self.name_mapping, self.reserved_names
        )
        modified_tree = tree.visit(transformer)

        return modified_tree.code

    def _collect_renameable_names(self, tree: cst.Module) -> set[str]:
        class NameCollector(cst.CSTVisitor):
            def __init__(self):
                self.function_names: set[str] = set()
                self.class_names: set[str] = set()
                self.method_names: set[str] = set()
                self.imported_names: set[str] = set()
                self.class_stack: list[str] = []

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                func_name = node.name.value
                if self.class_stack:
                    # This is a method (inside a class)
                    if not func_name.startswith("__") or not func_name.endswith("__"):
                        self.method_names.add(func_name)
                else:
                    # This is a function
                    self.function_names.add(func_name)

            def visit_ClassDef(self, node: cst.ClassDef) -> None:
                # Track class names
                class_name = node.name.value
                self.class_names.add(class_name)
                self.class_stack.append(class_name)

            def leave_ClassDef(self, original_node: cst.ClassDef) -> None:
                # Remove from class stack when leaving class
                if self.class_stack:
                    self.class_stack.pop()

            def visit_Import(self, node: cst.Import) -> None:
                # Track imported module names - don't rename these
                for name in node.names:
                    if isinstance(name, cst.ImportAlias):
                        if isinstance(name.name, cst.Attribute):
                            # Handle cases like import os.path
                            if isinstance(name.name.value, cst.Name):
                                self.imported_names.add(name.name.value.value)
                        elif isinstance(name.name, cst.Name):
                            self.imported_names.add(name.name.value)

                        # Handle aliases
                        if name.asname and isinstance(name.asname.name, cst.Name):
                            self.imported_names.add(name.asname.name.value)

            def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
                # Track imported names - don't rename these
                if isinstance(node.names, cst.ImportStar):
                    return

                # node.names is a sequence of ImportAlias nodes
                if hasattr(node.names, "__iter__"):
                    names = node.names
                else:
                    names = [node.names] if node.names else []

                for name in names:
                    if isinstance(name, cst.ImportAlias):
                        if isinstance(name.name, cst.Name):
                            self.imported_names.add(name.name.value)
                        if name.asname and isinstance(name.asname.name, cst.Name):
                            self.imported_names.add(name.asname.name.value)

        collector = NameCollector()
        tree.visit(collector)

        # Return all names except imported ones
        all_names = (
            collector.function_names | collector.class_names | collector.method_names
        )

        return all_names - collector.imported_names

    def get_name_mapping(self) -> dict[str, str]:
        return self.name_mapping.copy()

    def clear_mapping(self):
        self.name_mapping.clear()


class FunctionClassNameTransformer(ParentAwareTransformer):
    def __init__(self, name_mapping: dict[str, str], reserved_names: set[str]):
        super().__init__()
        self.name_mapping = name_mapping
        self.reserved_names = reserved_names

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        old_name = original_node.name.value

        # Don't rename reserved names
        if old_name in self.reserved_names:
            return updated_node

        # Apply mapping if exists
        if old_name in self.name_mapping:
            new_name = self.name_mapping[old_name]
            # Validate new name is not empty
            if new_name and new_name.strip() and new_name.isidentifier():
                return updated_node.with_changes(
                    name=updated_node.name.with_changes(value=new_name)
                )

        return updated_node

    def leave_ClassDef(
        self, original_node: cst.ClassDef, updated_node: cst.ClassDef
    ) -> cst.ClassDef:
        old_name = original_node.name.value

        # Don't rename reserved names
        if old_name in self.reserved_names:
            return updated_node

        # Apply mapping if exists
        if old_name in self.name_mapping:
            new_name = self.name_mapping[old_name]
            # Validate new name is not empty
            if new_name and new_name.strip() and new_name.isidentifier():
                return updated_node.with_changes(
                    name=updated_node.name.with_changes(value=new_name)
                )

        return updated_node

    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name) -> cst.Name:
        old_name = original_node.value

        # Don't rename reserved names
        if old_name in self.reserved_names:
            return updated_node

        # Apply mapping if exists
        if old_name in self.name_mapping:
            new_name = self.name_mapping[old_name]
            # Validate new name is not empty
            if new_name and new_name.strip() and new_name.isidentifier():
                return updated_node.with_changes(value=new_name)

        return updated_node
