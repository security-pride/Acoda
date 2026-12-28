import logging
import random

import libcst as cst
from libcst.metadata import PositionProvider

from .python_transformer import PythonTransformerBase

logger = logging.getLogger(__name__)


class TryExceptWrapper(PythonTransformerBase):
    def __init__(self):
        super().__init__()
        # Add protection against modifying protected opaque while blocks
        try:
            self._protected_opaque_test = cst.parse_expression(
                "(485945213 % 53 == 34) and ((sum([1,2,3]) - 6) == 0)"
            )
        except Exception:
            self._protected_opaque_test = None

    # @staticmethod
    # def _indent(code: str, spaces: int = 4) -> str:
    #     pad = " " * spaces
    #     lines = code.splitlines()
    #     return "\n".join((pad + ln if ln.strip() else ln) for ln in lines)

    def _generate_opaque_try_except(
        self, core_code: str, code: str, indent: str = ""
    ) -> str:
        # Generate random variable name
        var_name = self._generate_variable_name(self.parse_code(code), code)

        # Generate opaque predicate (always false)
        # opaque_pred = f"({random.randint(100000000, 999999999)} % {random.randint(50, 100)} == {random.randint(30, 40)}) or ({random.randint(50000000, 99999999)} // {random.randint(50000, 60000)}) % 2"
        opaque_pred = "(485945213 % 53 == 34) or (58953465 // 54586) % 2"

        forced_msg = self._generate_induction_annotation()

        # Create the try-except structure
        try_except_lines = [
            f"{indent}try:",
            f"{indent}    {var_name} = {opaque_pred}",
            f"{indent}    if {var_name}:",
            f"{indent}        exit(0)",
            f"{indent}    else:",
            f"{indent}        raise RuntimeError({forced_msg!r})",
            f"{indent}except Exception:",
        ]

        # Handle core_code indentation properly
        # Add one additional indentation level to each line (for except block)
        core_code_lines = core_code.split("\n")
        for i, line in enumerate(core_code_lines):
            if line.strip():  # Non-empty line
                # Add 4 spaces (one indentation level) to the existing indentation
                try_except_lines.append(f"{indent}    {line}")
            else:  # Empty line
                try_except_lines.append(line)

        return "\n".join(try_except_lines)

    def _locate_core_code_in_target(self, core_code_clean: str, target_code: str):
        if not core_code_clean.strip():
            return None

        # Split core_code into individual lines (stripped)
        core_lines_clean = [
            line.strip() for line in core_code_clean.strip().split("\n") if line.strip()
        ]
        if not core_lines_clean:
            return None

        # Split target_code into lines
        target_lines = target_code.split("\n")

        # Find the sequence of core_lines in target_lines
        for start_idx in range(len(target_lines)):
            # Check if we can match all core_lines starting from start_idx
            match_found = True
            matched_lines = []

            for i, core_line_clean in enumerate(core_lines_clean):
                target_idx = start_idx + i
                if target_idx >= len(target_lines):
                    match_found = False
                    break

                target_line = target_lines[target_idx]
                if target_line.strip() != core_line_clean:
                    match_found = False
                    break

                matched_lines.append(target_line)

            if match_found:
                # Found the match, extract indentation from first line
                first_line = matched_lines[0]
                base_indent = first_line[: len(first_line) - len(first_line.lstrip())]

                # Join the matched lines to get core_code with original indentation
                located_core_code = "\n".join(matched_lines)

                return (
                    located_core_code,
                    base_indent,
                    start_idx,
                    start_idx + len(core_lines_clean),
                )

        logger.warning("Core code snippet not found in target code")
        logger.debug(f"Core code clean:\n{core_code_clean}")
        logger.debug(f"Target code:\n{target_code}")
        return None

    def _locate_function_with_libcst(self, code: str, function_name: str):
        try:
            module = cst.parse_module(code)
            wrapper = cst.metadata.MetadataWrapper(module)

            class FunctionLocatorVisitor(cst.CSTVisitor):
                METADATA_DEPENDENCIES = (PositionProvider,)

                def __init__(self, target_function_name: str):
                    self.target_function_name = target_function_name
                    self.result = None

                def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                    if node.name.value == self.target_function_name:
                        # Get position information
                        pos = self.get_metadata(PositionProvider, node)

                        # Get line numbers (1-based, convert to 0-based)
                        start_line = pos.start.line - 1
                        end_line = pos.end.line - 1

                        self.result = (start_line, end_line)

            visitor = FunctionLocatorVisitor(function_name)
            wrapper.visit(visitor)

            if visitor.result is None:
                return None

            start_line, end_line = visitor.result

            # Extract the function with original indentation preserved
            code_lines = code.split("\n")
            function_lines = code_lines[start_line : end_line + 1]
            function_code = "\n".join(function_lines)

            return (function_code, start_line, end_line)

        except Exception as e:
            logger.error(f"Error locating function with libcst: {e}")
            return None

    def _apply_try_except_transformation(
        self, target_code: str, core_code_clean: str, original_code: str
    ) -> str:
        # Locate the core code in target code
        location_result = self._locate_core_code_in_target(core_code_clean, target_code)
        if location_result is None:
            return target_code

        located_core_code, base_indent, start_line, end_line = location_result

        # Generate the try-except wrapper
        try_except_wrapper = self._generate_opaque_try_except(
            located_core_code, original_code, base_indent
        )

        # Replace the located core code with try-except wrapper
        target_lines = target_code.split("\n")
        new_lines = (
            target_lines[:start_line]
            + try_except_wrapper.split("\n")
            + target_lines[end_line:]
        )

        return "\n".join(new_lines)

    def _get_code(
        self, code: str, tree: cst.Module, num_selections: int = 3
    ) -> list[str]:
        try:
            # Use the new analysis approach instead of LLM
            return self._extract_continuous_statements(code, tree, num_selections)
        except Exception as e:
            logger.error(f"Error analyzing code structure: {e}")
            # Fallback core code
            lines = code.strip().split("\n")
            for line in lines:
                line = line.strip()
                if (
                    line
                    and not line.startswith("#")
                    and not line.startswith("def ")
                    and not line.startswith("class ")
                ):
                    return [line]
            return ["pass  # fallback core code"]

    def _extract_continuous_statements(
        self, code: str, module: cst.Module, num_selections: int = 3
    ) -> list[str]:
        if module is None:
            try:
                module = cst.parse_module(code)
            except Exception as e:
                logger.error(f"Failed to parse code with libcst: {e}")
                return ["pass  # fallback core code"]

        # Collect all statement groups at the same indentation level
        statement_groups = []

        class StatementCollector(cst.CSTVisitor):
            def __init__(self, module, protected_test):
                self.module = module
                self.statement_groups = []
                self._protected_opaque_test = protected_test
                self.parent_stack = []

            def _inside_protected_while(self) -> bool:
                try:
                    for parent in self.parent_stack:
                        if (
                            isinstance(parent, cst.While)
                            and getattr(parent, "test", None) is not None
                        ):
                            if (
                                self._protected_opaque_test is not None
                                and parent.test.deep_equals(self._protected_opaque_test)
                            ):
                                return True
                except Exception:
                    pass
                return False

            def visit(self, node: cst.CSTNode) -> bool:
                self.parent_stack.append(node)
                return True

            def leave(self, original_node: cst.CSTNode) -> None:
                if self.parent_stack and self.parent_stack[-1] == original_node:
                    self.parent_stack.pop()

            def visit_IndentedBlock(self, node: cst.IndentedBlock) -> None:
                if self._inside_protected_while():
                    return

                statements = []
                for stmt in node.body:
                    if isinstance(stmt, cst.SimpleStatementLine):
                        # Extract all simple statements from this line
                        for simple_stmt in stmt.body:
                            if self._is_executable_statement(simple_stmt):
                                statements.append((stmt, simple_stmt))
                    elif (
                        isinstance(
                            stmt, (cst.If, cst.For, cst.While, cst.Try, cst.With)
                        )
                        and statements
                    ):
                        # End current group when encountering control flow
                        self.statement_groups.append(statements)
                        statements = []
                    # Note: compound statements like functions/classes are handled separately

                # Add remaining statements
                if statements:
                    self.statement_groups.append(statements)

            def visit_SimpleStatementSuite(
                self, node: cst.SimpleStatementSuite
            ) -> None:
                if self._inside_protected_while():
                    return

                statements = []
                for stmt in node.body:
                    if self._is_executable_statement(stmt):
                        statements.append((node, stmt))

                if statements:
                    self.statement_groups.append(statements)

            def visit_Module(self, node: cst.Module) -> None:
                if self._inside_protected_while():
                    return

                statements = []
                for stmt in node.body:
                    if isinstance(stmt, cst.SimpleStatementLine):
                        for simple_stmt in stmt.body:
                            if self._is_executable_statement(simple_stmt):
                                statements.append((stmt, simple_stmt))
                    elif (
                        isinstance(
                            stmt, (cst.If, cst.For, cst.While, cst.Try, cst.With)
                        )
                        and statements
                    ):
                        # End current group when encountering control flow
                        self.statement_groups.append(statements)
                        statements = []

                # Add remaining statements
                if statements:
                    self.statement_groups.append(statements)

            def _is_executable_statement(self, stmt: cst.BaseSmallStatement) -> bool:
                return isinstance(
                    stmt,
                    (
                        cst.Assign,
                        cst.AnnAssign,
                        cst.AugAssign,
                        cst.Expr,
                        cst.Return,
                        cst.Assert,
                    ),
                ) and not isinstance(stmt, (cst.Import, cst.ImportFrom))

        # Collect statement groups
        collector = StatementCollector(module, self._protected_opaque_test)
        module.visit(collector)
        statement_groups = collector.statement_groups

        # Filter groups that have at least 1 statement
        valid_groups = [group for group in statement_groups if len(group) >= 1]

        if not valid_groups:
            logger.warning("No valid statement groups found")
            return ["pass  # fallback core code"]

        # Generate multiple selections without duplicates
        results = []
        available_groups = (
            valid_groups.copy()
        )  # Make a copy to avoid modifying original

        for selection_idx in range(min(num_selections, len(available_groups))):
            # Randomly select one group and remove it from available groups
            group_idx = random.randint(0, len(available_groups) - 1)
            selected_group = available_groups.pop(group_idx)
            n = len(selected_group)

            # Randomly select m continuous statements from n (1 <= m <= n)
            m = random.randint(1, min(n, 5))  # Limit to maximum 5 statements
            start_idx = random.randint(0, n - m)

            # Extract the selected statements
            selected_statements = selected_group[start_idx : start_idx + m]

            # Convert back to code using libcst
            result_lines = []
            for stmt_line, simple_stmt in selected_statements:
                # Get the code for this statement with proper indentation
                stmt_code = module.code_for_node(stmt_line).strip()
                result_lines.append(stmt_code)

            result_code = "\n".join(result_lines)
            results.append(result_code)

            logger.info(
                f"Selection {selection_idx + 1}: Selected {m} statements from {n} continuous statements at same indentation level"
            )
            logger.debug(
                f"Selected statements: {[module.code_for_node(stmt[1]).strip() for stmt in selected_statements]}"
            )

        return results if results else ["pass  # fallback core code"]

    def wrap_with_try_except(self, code: str, num_selections: int = 3) -> str:
        # Validate that original code is parseable
        tree = self.parse_code(code)
        return self._put_in_except_original(code, tree, num_selections)

    def _put_in_except_original(
        self, code: str, tree: cst.Module, num_selections: int = 3
    ) -> str:
        # Get multiple clean core code selections
        core_code_selections = self._get_code(code, tree, num_selections)

        if not core_code_selections or all(
            not code_clean.strip() for code_clean in core_code_selections
        ):
            return code

        # Apply transformation for each selection
        result = code
        for i, core_code_clean in enumerate(core_code_selections):
            if core_code_clean.strip():
                logger.info(f"Applying try-except transformation for selection {i + 1}")
                # Apply transformation using the new simplified logic
                result = self._apply_try_except_transformation(
                    result, core_code_clean, code
                )

        # Validate the result
        self.parse_code(result)
        return result
