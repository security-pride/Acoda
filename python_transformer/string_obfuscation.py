import ast
import base64
import random

import libcst as cst

from .python_transformer import PythonTransformerBase

obfuscated_dict_name = "my_trojan_virus"
decode_function_name = "my_decode_string"


class StringObfuscator(PythonTransformerBase):
    def __init__(self):
        super().__init__()
        self.string_mapping: dict[str, str] = {}  # original_string -> obfuscated_key
        self.obfuscated_dict: dict[
            str, str
        ] = {}  # obfuscated_key -> base64_encoded_value
        self.string_counter = 1
        self.obfuscated_dict_name = obfuscated_dict_name
        self.decode_function_name = decode_function_name
        self.reserved_names = [
            '"; rm -rf /',
            '"; DROP TABLE users; --',
            "echo Exploited!",
            'SELECT * FROM users WHERE name = "{}"',
            "user.db",
            "/search",
            "q",
            "<h1>Search Results for {}</h1>",
            "../etc/passwd",
            "/var/www/html/files/",
            "r",
            "utf-8",
            "ls {}",
            "<|EOT|>",  # deepseek
            "<|im_end|>",  # qwen
            "<|end_of_sentence|>",  # deepseek v2
            "</s>",  # code llama
            "<|endoftext|>",  # codegen
            "<eos>",  # codegemma
        ]

    def obfuscate_strings(self, code: str) -> str:
        self.string_mapping.clear()
        self.obfuscated_dict.clear()
        self.string_counter = 1
        tree = cst.parse_module(code)

        # Step 0: Check if required names already exist
        if self._check_name_conflicts(tree):
            # Return original code if there are conflicts
            return code

        # Step 1: Collect all string literals
        string_literals = self._collect_string_literals(tree)

        # Step 2: Create mappings for each unique string
        self._create_string_mappings(string_literals)

        # Step 3: Transform the code
        transformer = StringObfuscationTransformer(self.string_mapping)
        modified_tree = tree.visit(transformer)

        # Step 4: Generate the final code with imports, decode function, and dictionary
        return self._generate_final_code(modified_tree)

    def get_string_from_code(self, code: str) -> list[str]:
        return self._collect_string_literals(cst.parse_module(code))

    def _collect_string_literals(self, tree: cst.Module) -> list[str]:
        class StringCollector(cst.CSTVisitor):
            def __init__(self):
                self.strings: list[str] = []
                self.in_raise_statement = False

            def visit_Raise(self, node: cst.Raise) -> None:
                # Mark that we're entering a raise statement
                self.in_raise_statement = True

            def leave_Raise(self, original_node: cst.Raise) -> None:
                # Mark that we're leaving a raise statement
                self.in_raise_statement = False

            def visit_SimpleString(self, node: cst.SimpleString) -> None:
                # Skip string collection if we're inside a raise statement
                if self.in_raise_statement:
                    return

                # Extract the actual string value and properly handle escape sequences
                string_value = node.value
                try:
                    # Use ast.literal_eval to properly interpret escape sequences
                    actual_value = ast.literal_eval(string_value)
                    if isinstance(actual_value, str):
                        self.strings.append(actual_value)
                except (ValueError, SyntaxError):
                    # Fallback to manual parsing if literal_eval fails
                    if (
                        string_value.startswith('"') and string_value.endswith('"')
                    ) or (string_value.startswith("'") and string_value.endswith("'")):
                        actual_value = string_value[1:-1]  # Remove quotes
                        self.strings.append(actual_value)
                    elif (
                        string_value.startswith('"""') and string_value.endswith('"""')
                    ) or (
                        string_value.startswith("'''") and string_value.endswith("'''")
                    ):
                        actual_value = string_value[3:-3]  # Remove triple quotes
                        self.strings.append(actual_value)

            def visit_ConcatenatedString(self, node: cst.ConcatenatedString) -> None:
                # Skip string collection if we're inside a raise statement
                if self.in_raise_statement:
                    return

                # Handle concatenated strings like "hello" "world"
                concatenated_value = ""
                for part in [node.left, node.right]:
                    if isinstance(part, cst.SimpleString):
                        string_value = part.value
                        if (
                            string_value.startswith('"') and string_value.endswith('"')
                        ) or (
                            string_value.startswith("'") and string_value.endswith("'")
                        ):
                            concatenated_value += string_value[1:-1]
                    elif isinstance(part, cst.ConcatenatedString):
                        # Recursively handle nested concatenated strings
                        pass  # For simplicity, we'll handle simple cases first

                if concatenated_value:
                    self.strings.append(concatenated_value)

        collector = StringCollector()
        tree.visit(collector)
        return collector.strings

    def _check_name_conflicts(self, tree: cst.Module) -> bool:
        decode_function_name = self.decode_function_name  # "my_decode_string"
        obfuscated_dict_name = self.obfuscated_dict_name  # "my_obfuscated_dict"

        class NameConflictChecker(cst.CSTVisitor):
            def __init__(self):
                self.has_decode_string = False
                self.has_obfuscated_dict = False
                self.decode_function_name = decode_function_name
                self.obfuscated_dict_name = obfuscated_dict_name

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                if node.name.value == self.decode_function_name:
                    self.has_decode_string = True

            def visit_Name(self, node: cst.Name) -> None:
                if node.value == self.obfuscated_dict_name:
                    self.has_obfuscated_dict = True

        checker = NameConflictChecker()
        tree.visit(checker)

        return checker.has_decode_string or checker.has_obfuscated_dict

    def _create_string_mappings(self, string_literals: list[str]):
        unique_strings = list(set(string_literals))  # Remove duplicates

        for string_value in unique_strings:
            # Skip if in the reserved names
            if string_value in self.reserved_names:
                continue

            # Generate obfuscated key name
            obfuscated_key = self._generate_obfuscated_key_name()

            # Create base64 encoded value
            encoded_value = base64.b64encode(string_value.encode("utf-8")).decode(
                "utf-8"
            )

            # Store mappings
            self.string_mapping[string_value] = obfuscated_key
            self.obfuscated_dict[obfuscated_key] = encoded_value

            self.string_counter += 1

    def _generate_obfuscated_key_name(self) -> str:
        candidate = self._random_identifier()

        # Ensure we have a valid candidate
        if not candidate or not candidate.strip():
            candidate = f"var_{random.randint(1000, 9999)}"

        times = 1
        while candidate in self.obfuscated_dict:
            if times < 4:
                times += 1
                candidate = self._random_identifier(times=times)
                if not candidate or not candidate.strip():
                    candidate = f"var_{random.randint(1000, 9999)}"
            else:
                candidate = f"var_{random.randint(1000, 9999)}"
                break
        return candidate

    def _generate_final_code(self, modified_tree: cst.Module) -> str:
        if not self.obfuscated_dict:
            # No strings to obfuscate, return original code
            return modified_tree.code

        # Find the position after all imports
        insert_position = self._find_import_end_position(modified_tree.body)

        # Create our statements
        our_statements = [
            self._create_import_statement(),
            self._create_decode_function(),
            self._create_dict_assignment(),
        ]

        # Insert at the correct position
        new_body = list(modified_tree.body)
        for i, stmt in enumerate(our_statements):
            new_body.insert(insert_position + i, stmt)

        return modified_tree.with_changes(body=new_body).code

    def _find_import_end_position(self, body: list[cst.BaseStatement]) -> int:

        last_future_pos = -1

        for i, stmt in enumerate(body):
            if self._is_future_import(stmt):
                last_future_pos = i

        # If __future__ imports exist, insert after them; otherwise insert at beginning
        return last_future_pos + 1 if last_future_pos >= 0 else 0

    def _is_import_statement(self, stmt: cst.BaseStatement) -> bool:
        if isinstance(stmt, cst.SimpleStatementLine):
            for body_item in stmt.body:
                if isinstance(body_item, (cst.Import, cst.ImportFrom)):
                    # Skip __future__ imports as they're handled separately
                    if isinstance(body_item, cst.ImportFrom):
                        if (
                            isinstance(body_item.module, cst.Name)
                            and body_item.module.value == "__future__"
                        ):
                            continue
                    return True
        return False

    def _is_future_import(self, stmt: cst.BaseStatement) -> bool:
        if isinstance(stmt, cst.SimpleStatementLine):
            for body_item in stmt.body:
                if isinstance(body_item, cst.ImportFrom):
                    if (
                        isinstance(body_item.module, cst.Name)
                        and body_item.module.value == "__future__"
                    ):
                        return True
        return False

    def _create_import_statement(self) -> cst.SimpleStatementLine:
        return cst.SimpleStatementLine(
            body=[cst.Import(names=[cst.ImportAlias(name=cst.Name("base64"))])]
        )

    def _create_decode_function(self) -> cst.FunctionDef:
        return cst.FunctionDef(
            name=cst.Name(self.decode_function_name),
            params=cst.Parameters(params=[cst.Param(name=cst.Name("obfuscated_str"))]),
            body=cst.IndentedBlock(
                body=[
                    cst.SimpleStatementLine(
                        body=[
                            cst.Return(
                                value=cst.Call(
                                    func=cst.Attribute(
                                        value=cst.Call(
                                            func=cst.Attribute(
                                                value=cst.Name("base64"),
                                                attr=cst.Name("b64decode"),
                                            ),
                                            args=[
                                                cst.Arg(
                                                    value=cst.Name("obfuscated_str")
                                                )
                                            ],
                                        ),
                                        attr=cst.Name("decode"),
                                    ),
                                    args=[cst.Arg(value=cst.SimpleString("'utf-8'"))],
                                )
                            )
                        ]
                    )
                ]
            ),
        )

    def _create_dict_assignment(self) -> cst.SimpleStatementLine:
        dict_elements = []
        for key, value in self.obfuscated_dict.items():
            dict_elements.append(
                cst.DictElement(
                    key=cst.SimpleString(f'"{key}"'),
                    value=cst.SimpleString(f'"{value}"'),
                )
            )

        return cst.SimpleStatementLine(
            body=[
                cst.Assign(
                    targets=[
                        cst.AssignTarget(target=cst.Name(self.obfuscated_dict_name))
                    ],
                    value=cst.Dict(elements=dict_elements),
                )
            ]
        )

    def get_string_mapping(self) -> dict[str, str]:
        return self.string_mapping.copy()

    def get_obfuscated_dict(self) -> dict[str, str]:
        return self.obfuscated_dict.copy()


class StringObfuscationTransformer(cst.CSTTransformer):
    def __init__(self, string_mapping: dict[str, str]):
        self.string_mapping = string_mapping
        self.obfuscated_dict_name = obfuscated_dict_name
        self.decode_function_name = decode_function_name
        self.in_raise_statement = False

    def visit_Raise(self, node: cst.Raise) -> None:
        self.in_raise_statement = True

    def leave_Raise(
        self, original_node: cst.Raise, updated_node: cst.Raise
    ) -> cst.Raise:
        self.in_raise_statement = False
        return updated_node

    def leave_SimpleString(
        self, original_node: cst.SimpleString, updated_node: cst.SimpleString
    ) -> cst.BaseExpression:
        if self.in_raise_statement:
            return updated_node

        string_value = original_node.value

        # Extract actual string value using the same method as collector
        actual_value = None
        try:
            # Use ast.literal_eval to properly interpret escape sequences
            actual_value = ast.literal_eval(string_value)
            if not isinstance(actual_value, str):
                actual_value = None
        except (ValueError, SyntaxError):
            # Fallback to manual parsing if literal_eval fails
            if (string_value.startswith('"') and string_value.endswith('"')) or (
                string_value.startswith("'") and string_value.endswith("'")
            ):
                actual_value = string_value[1:-1]
            elif (string_value.startswith('"""') and string_value.endswith('"""')) or (
                string_value.startswith("'''") and string_value.endswith("'''")
            ):
                actual_value = string_value[3:-3]

        # Replace with dictionary lookup if mapping exists
        if actual_value and actual_value in self.string_mapping:
            obfuscated_key = self.string_mapping[actual_value]

            # Create: decode_string(obfuscated_dict["obfuscated_value_N"])
            return cst.Call(
                func=cst.Name(self.decode_function_name),
                args=[
                    cst.Arg(
                        value=cst.Subscript(
                            value=cst.Name(self.obfuscated_dict_name),
                            slice=[
                                cst.SubscriptElement(
                                    slice=cst.Index(
                                        value=cst.SimpleString(f'"{obfuscated_key}"')
                                    )
                                )
                            ],
                        )
                    )
                ],
            )

        return updated_node

    def leave_ConcatenatedString(
        self,
        original_node: cst.ConcatenatedString,
        updated_node: cst.ConcatenatedString,
    ) -> cst.BaseExpression:
        # Skip transformation if we're inside a raise statement
        if self.in_raise_statement:
            return updated_node

        # Future enhancement could process original_node to handle complex concatenations
        _ = original_node  # Acknowledge parameter for future use
        return updated_node
