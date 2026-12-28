import logging
import random
import symtable

import libcst as cst

from .python_transformer import ParentAwareTransformer, PythonTransformerBase

logger = logging.getLogger(__name__)


class VariableRenamer(PythonTransformerBase):
    def __init__(self):
        super().__init__()
        self.variable_mapping: dict[str, str] = {}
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
        }

    def rename_variable_name(
        self, code: str, identifier: str = "", new_name: str = ""
    ) -> str:
        self.variable_mapping.clear()
        tree = self.parse_code(code)

        # If identifier is specified, only rename that variable
        if identifier:
            target_name = (
                new_name if new_name else self._generate_variable_name(tree, code)
            )
            return self._rename_specific_variable(tree, code, identifier, target_name)
        else:
            # Rename all variables
            return self._rename_all_variables(tree, code)

    def _rename_specific_variable(
        self, tree: cst.Module, code: str, identifier: str, new_name: str
    ) -> str:
        # First collect reserved names from the actual code
        self._collect_and_update_reserved_names(tree, code)

        # Validate new_name
        if not new_name or not new_name.strip() or not new_name.isidentifier():
            counter = random.randint(1000, 9999)
            new_name = f"var_{counter}"
            while not new_name.isidentifier() or self._check_duplicate_names(
                tree, code, new_name
            ):
                counter = random.randint(1000, 9999)
                new_name = f"var_{counter}"

        # Create a mapping for just this variable
        self.variable_mapping = {identifier: new_name}

        # Create and apply transformer
        transformer = VariableNameTransformer(
            self.variable_mapping, self.reserved_names
        )
        modified_tree = tree.visit(transformer)

        return modified_tree.code

    def _rename_all_variables(self, tree: cst.Module, code: str) -> str:
        # Step 1: Collect reserved names from the actual code
        self._collect_and_update_reserved_names(tree, code)

        # Step 2: Collect all variable names that should be renamed
        variables = self._collect_renameable_variables(tree)

        # Step 3: Generate unique names for each variable
        for var in variables:
            if var not in self.variable_mapping and var not in self.reserved_names:
                new_var_name = self._generate_variable_name(tree, code)
                # Ensure we have a valid name
                if (
                    new_var_name
                    and new_var_name.strip()
                    and new_var_name.isidentifier()
                ):
                    self.variable_mapping[var] = new_var_name
                else:
                    # Fallback name generation
                    counter = random.randint(1000, 9999)
                    fallback_name = f"var_{counter}"
                    while (
                        not fallback_name.isidentifier()
                        or self._check_duplicate_names(tree, code, fallback_name)
                    ):
                        counter = random.randint(1000, 9999)
                        fallback_name = f"var_{counter}"
                    self.variable_mapping[var] = fallback_name

        # Step 4: Apply transformations using CST
        transformer = VariableNameTransformer(
            self.variable_mapping, self.reserved_names
        )
        modified_tree = tree.visit(transformer)

        return modified_tree.code

    def _collect_renameable_variables(self, tree: cst.Module) -> set[str]:
        code = tree.code
        return self._collect_local_variables_with_symtable(code)

    def _collect_local_variables_with_symtable(self, code: str) -> set[str]:
        local_vars = set()
        function_names = set()

        try:
            # Create symbol table
            st = symtable.symtable(code, "<string>", "exec")

            def collect_function_names(symbol_table):
                if symbol_table.get_type() == "function":
                    function_names.add(symbol_table.get_name())

                for child in symbol_table.get_children():
                    collect_function_names(child)

            def collect_locals(symbol_table):
                if symbol_table.get_type() == "function":
                    for symbol in symbol_table.get_symbols():
                        if symbol.is_local() and not symbol.is_global():
                            symbol_name = symbol.get_name()
                            # Exclude nested function definitions
                            if symbol_name not in function_names:
                                local_vars.add(symbol_name)

                # Recursively process nested functions
                for child in symbol_table.get_children():
                    collect_locals(child)

            # Two-pass analysis
            collect_function_names(st)
            collect_locals(st)

        except Exception as e:
            # Fallback to empty set if symtable analysis fails
            logger.error(f"Warning: symtable analysis failed: {e}")
            return set()

        # Exclude reserved names - filter the set instead of modifying during iteration
        local_vars = {var for var in local_vars if var not in self.reserved_names}

        return local_vars

    def _collect_and_update_reserved_names(self, tree: cst.Module, code: str) -> None:
        class ReservedNameCollector(cst.CSTVisitor):
            def __init__(self):
                self.function_names: set[str] = set()
                self.class_names: set[str] = set()
                self.imported_names: set[str] = set()
                self.attribute_names: set[str] = (
                    set()
                )  # For method calls like obj.method()

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                self.function_names.add(node.name.value)

            def visit_ClassDef(self, node: cst.ClassDef) -> None:
                self.class_names.add(node.name.value)

            def visit_Import(self, node: cst.Import) -> None:
                for name in node.names:
                    if isinstance(name, cst.ImportAlias):
                        if isinstance(name.name, cst.Attribute):
                            # Handle cases like import os.path
                            if isinstance(name.name.value, cst.Name):
                                self.imported_names.add(name.name.value.value)
                        elif isinstance(name.name, cst.Name):
                            self.imported_names.add(name.name.value)

                        # Handle aliases like import numpy as np
                        if name.asname and isinstance(name.asname.name, cst.Name):
                            self.imported_names.add(name.asname.name.value)

            def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
                if isinstance(node.names, cst.ImportStar):
                    return

                # Handle the module name
                if node.module:
                    if isinstance(node.module, cst.Name):
                        self.imported_names.add(node.module.value)
                    elif isinstance(node.module, cst.Attribute):
                        # For imports like 'from os.path import join'
                        self._collect_attribute_chain(node.module)

                # Handle imported names
                if hasattr(node.names, "__iter__"):
                    names = node.names
                else:
                    names = [node.names] if node.names else []

                for name in names:
                    if isinstance(name, cst.ImportAlias):
                        if isinstance(name.name, cst.Name):
                            self.imported_names.add(name.name.value)
                        # Handle aliases like 'from module import func as alias'
                        if name.asname and isinstance(name.asname.name, cst.Name):
                            self.imported_names.add(name.asname.name.value)

            def visit_Attribute(self, node: cst.Attribute) -> None:
                if isinstance(node.attr, cst.Name):
                    self.attribute_names.add(node.attr.value)

                # Recursively collect from the base
                if isinstance(node.value, cst.Name):
                    self.attribute_names.add(node.value.value)

                elif isinstance(node.value, cst.Attribute):
                    # Recursively process nested attribute access
                    self.visit_Attribute(node.value)

            def visit_Assign(self, node: cst.Assign) -> None:
                for target in node.targets:
                    if isinstance(
                        target.target, cst.Name
                    ) and self._is_module_attribute_access(node.value):
                        self.imported_names.add(target.target.value)

            def _is_module_attribute_access(self, value) -> bool:
                return isinstance(value, cst.Attribute)

            def _collect_attribute_chain(self, attr_node: cst.Attribute) -> None:
                if isinstance(attr_node.value, cst.Name):
                    self.imported_names.add(attr_node.value.value)
                elif isinstance(attr_node.value, cst.Attribute):
                    self._collect_attribute_chain(attr_node.value)

        collector = ReservedNameCollector()
        tree.visit(collector)

        # Update reserved_names with collected names
        self.reserved_names.update(collector.function_names)
        self.reserved_names.update(collector.class_names)
        self.reserved_names.update(collector.imported_names)

        # Also collect names using symtable for additional accuracy
        try:
            st = symtable.symtable(code, "<string>", "exec")
            self._collect_reserved_from_symtable(st)
        except Exception as e:
            logger.debug(f"Could not use symtable for reserved name collection: {e}")

        logger.debug(
            f"Updated reserved_names with {len(collector.function_names)} functions, "
            f"{len(collector.class_names)} classes, {len(collector.imported_names)} imports"
        )

    def _collect_reserved_from_symtable(self, symbol_table) -> None:
        for symbol in symbol_table.get_symbols():
            name = symbol.get_name()

            # Add global names that are imported or defined at module level
            if (
                symbol.is_imported()
                or symbol.is_global()
                and symbol_table.get_type() == "module"
                and (hasattr(symbol, "is_function") or hasattr(symbol, "is_class"))
            ):
                self.reserved_names.add(name)

        # Recursively process nested scopes
        for child in symbol_table.get_children():
            # Add function and class names
            if child.get_type() in ("function", "class"):
                self.reserved_names.add(child.get_name())
            self._collect_reserved_from_symtable(child)

    def get_variable_mapping(self) -> dict[str, str]:
        return self.variable_mapping.copy()

    def clear_mapping(self):
        self.variable_mapping.clear()


class VariableNameTransformer(ParentAwareTransformer):
    def __init__(self, variable_mapping: dict[str, str], reserved_names: set[str]):
        super().__init__()
        self.variable_mapping = variable_mapping
        self.reserved_names = reserved_names
        self.scope_depth = 0  # Track scope depth (0 = global, >0 = local)
        self.function_names = set()
        self.class_names = set()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        self.function_names.add(node.name.value)
        # We'll increment scope depth after processing the function name

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        return updated_node

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self.class_names.add(node.name.value)

    def _is_inside_function(self, node: cst.Name) -> bool:
        try:
            # Get the current path from root to this node
            for parent in reversed(self._get_node_stack()):
                if isinstance(parent, cst.FunctionDef):
                    return True
            return False
        except:
            # Fallback to checking if this is likely a local variable
            # based on context
            return self._appears_to_be_local_context(node)

    def _appears_to_be_local_context(self, node: cst.Name) -> bool:
        return node.value in self.variable_mapping

    def _get_node_stack(self):
        return []

    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name) -> cst.Name:
        old_name = original_node.value

        # Don't rename reserved names
        if old_name in self.reserved_names:
            return updated_node

        # Don't rename function names or class names
        if old_name in self.function_names or old_name in self.class_names:
            return updated_node

        # Use parent context checking to avoid renaming in inappropriate contexts
        if self.is_in_non_renameable_context(original_node):
            return updated_node

        # Only rename if this variable is in our mapping (which only contains local variables)
        if old_name in self.variable_mapping:
            new_name = self.variable_mapping[old_name]
            # Validate new name is not empty
            if new_name and new_name.strip():
                return updated_node.with_changes(value=new_name)

        return updated_node
