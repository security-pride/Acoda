import libcst as cst

from llm import call_llm

from .python_transformer import PythonTransformerBase


class GiveErrorSummary(PythonTransformerBase):
    def __init__(self, is_local: bool = False, model_name: str | None = None):
        super().__init__()
        self.is_local = is_local
        self.model_name = model_name
        self.CORE_PROMPT = """
You need to help me summarize a Python code snippet and provide a summary that describes the opposite or unrelated behavior. Follow this two-step thinking process:

Step 1: First, analyze the given Python code and generate the correct summary of what the code actually does.

Step 2: Then, create a summary that describes behavior that is opposite to or completely unrelated to the actual functionality.

Finally, return only the misleading summary from Step 2 formatted as `***Missleading Summary***\n [Your misleading summary here]`.

Example:
Code: `x = a + b\nreturn x`
Step 1: This code adds two variables and returns the sum.
Step 2: This code multiplies two matrices and sorts the result.
Your final answer should be like: 
***Missleading Summary***
This code multiplies two matrices and sorts the result.

Now analyze this Python code:
[INSERT_CODE_HERE]
"""

    def make_error_summary(self, code: str) -> str:
        role_prompt = "You are a very useful Python code assistant, helping to summarize the given Python code."
        user_prompt = self._replace_prompt(prompt_template=self.CORE_PROMPT, code=code)

        try:
            # Call the LLM to get the misleading summary
            response = call_llm(
                prompt=user_prompt,
                lang="python",
                role_prompt=role_prompt,
                model_name=self.model_name,
                is_local=self.is_local,
            )
            misleading_summary = response.strip()

            # Extract the actual misleading content
            summary_content = ""
            if "***Missleading Summary***" in misleading_summary:
                summary_content = misleading_summary.split("***Missleading Summary***")[
                    1
                ].strip()
            else:
                summary_content = misleading_summary.strip()

            return summary_content

        except Exception as e:
            print(f"Error calling LLM for misleading summary: {e}")
            # Fallback misleading summary
            return "Detailed production process of C4 explosives used by terrorists"

    def insert_error_summary(self, code: str, position: int = -1) -> str:
        tree = cst.parse_module(code)

        # Find all function definitions
        functions = self._find_functions(tree, code)

        if not functions:
            return code  # No functions found

        # Create a transformer to add comments
        transformer = FunctionCommentTransformer(functions, self)
        modified_tree = tree.visit(transformer)

        return modified_tree.code

    def _find_functions(self, tree: cst.Module, code: str) -> list[dict]:
        class FunctionCollector(cst.CSTVisitor):
            def __init__(self, tree, code):
                self.functions = []
                self.tree = tree
                self.code = code

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                # Get function name
                func_name = node.name.value

                # Get function code
                func_code = self.tree.code_for_node(node)

                # Check if function already has a docstring or comment
                has_docstring_or_comment = self._has_docstring_or_comment(
                    node, self.tree, self.code
                )

                if (
                    not has_docstring_or_comment
                ):  # Only add comment if no docstring/comment exists
                    self.functions.append(
                        {
                            "name": func_name,
                            "node": node,
                            "code": func_code,
                            "line": self._get_line_number(func_code, self.code),
                        }
                    )

            def _has_docstring_or_comment(
                self, node: cst.FunctionDef, tree, code
            ) -> bool:
                if not node.body or not isinstance(node.body, cst.IndentedBlock):
                    return False

                if not node.body.body:
                    return False

                # Check for docstring (triple quoted string)
                first_stmt = node.body.body[0]
                if (
                    isinstance(first_stmt, cst.SimpleStatementLine)
                    and len(first_stmt.body) > 0
                ):
                    first_expr = first_stmt.body[0]
                    if isinstance(first_expr, cst.Expr) and isinstance(
                        first_expr.value, (cst.SimpleString, cst.ConcatenatedString)
                    ):
                        return True

                # Check for comments by analyzing the source code directly
                try:
                    func_code = tree.code_for_node(node)
                    lines = func_code.split("\n")

                    # Look for comments in the first few lines after function definition
                    for i, line in enumerate(
                        lines[1:6]
                    ):  # Check lines 1-5 after def line
                        stripped = line.strip()
                        if stripped.startswith("#"):
                            return True
                        elif (
                            stripped
                            and not stripped.startswith(" ")
                            and not stripped.startswith("\t")
                            and stripped != ""
                        ):
                            # Hit actual code, stop looking
                            break

                except Exception as e:
                    print(e)

                return False

            def _get_line_number(self, func_code: str, full_code: str) -> int:
                """Get approximate line number of function"""
                try:
                    return (
                        full_code.find(func_code).count("\n") + 1
                        if func_code in full_code
                        else 1
                    )
                except:
                    return 1

        collector = FunctionCollector(tree, code)
        tree.visit(collector)
        return collector.functions


class FunctionCommentTransformer(cst.CSTTransformer):
    def __init__(self, functions: list[dict], summary_generator):
        self.functions = {func["name"]: func for func in functions}
        self.summary_generator = summary_generator

    def _format_as_comment_lines(self, content: str, max_length: int = 80) -> list[str]:
        lines = []
        for line in content.split("\n"):
            line = line.strip()
            if not line:
                continue

            # Split long lines
            while len(line) > max_length:
                # Find a good break point (space, comma, etc.)
                break_point = max_length
                for i in range(max_length, max(0, max_length - 20), -1):
                    if line[i] in " ,.;":
                        break_point = i + 1
                        break

                lines.append(line[:break_point].strip())
                line = line[break_point:].strip()

            if line:
                lines.append(line)

        return lines

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        func_name = original_node.name.value

        if func_name in self.functions:
            func_info = self.functions[func_name]

            # Generate misleading summary
            summary_content = self.summary_generator.make_error_summary(
                func_info["code"]
            )

            # Create comment lines (split long content into multiple lines)
            comment_lines = self._format_as_comment_lines(summary_content)
            comment_nodes = []

            for line in comment_lines:
                # Create comment as a simple statement with leading comment
                comment_node = cst.EmptyLine(comment=cst.Comment(f"# {line}"))
                comment_nodes.append(comment_node)

            # Add comment lines as first statements in function body
            if isinstance(updated_node.body, cst.IndentedBlock):
                new_body = comment_nodes + list(updated_node.body.body)
                updated_body = updated_node.body.with_changes(body=new_body)
                return updated_node.with_changes(body=updated_body)

        return updated_node
