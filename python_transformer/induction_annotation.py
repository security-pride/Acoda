import random

import libcst as cst

# Import the induction lists (you may need to adjust the path)
from .python_transformer import PythonTransformerBase


class InductionAnnotation(PythonTransformerBase):
    def __init__(self):
        super().__init__()

    def insert_induction_annotations(
        self, code: str, position: int = -1, ratio: float = 0.1
    ) -> str:
        tree = self.parse_code(code)

        if position >= 0:
            # Insert annotation at specified position
            return self._insert_annotation_at_position(code, position)
        else:
            # Insert annotations based on ratio
            return self._insert_annotations_by_ratio(tree, code, ratio)

    def _insert_annotation_at_position(self, code: str, position: int) -> str:
        lines = code.split("\n")

        # Ensure position is within bounds
        if position < 0:
            position = 0
        elif position > len(lines):
            position = len(lines)

        # Check if the specified position is inside a comment block
        position = self._find_safe_insertion_position(lines, position)

        # Generate annotation content as comment block
        annotation_content = self._generate_induction_annotation()
        comment_lines = self._format_as_python_comment(annotation_content)

        # Insert the annotation at the specified position
        for i, comment_line in enumerate(reversed(comment_lines)):
            lines.insert(position, comment_line)

        return "\n".join(lines)

    def _format_as_python_comment(self, content: str) -> list[str]:
        comment_lines = []
        for line in content.split("\n"):
            if line.strip():
                comment_lines.append(f"# {line}")
            else:
                comment_lines.append(line)
        return comment_lines

    def _find_safe_insertion_position(
        self, lines: list[str], preferred_position: int
    ) -> int:
        # Check if we're inside a multiline string/comment at the preferred position
        in_multiline_string = False
        string_delimiter = None

        for i in range(min(preferred_position, len(lines))):
            line = lines[i].strip()

            # Check for triple quotes
            if '"""' in line or "'''" in line:
                if not in_multiline_string:
                    in_multiline_string = True
                    string_delimiter = '"""' if '"""' in line else "'''"
                elif ('"""' in line and string_delimiter == '"""') or (
                    "'''" in line and string_delimiter == "'''"
                ):
                    in_multiline_string = False
                    string_delimiter = None

        # If preferred position is inside a comment, find the next safe position
        if in_multiline_string or (
            preferred_position < len(lines)
            and (
                lines[preferred_position].strip().startswith("#")
                or lines[preferred_position].strip().startswith('"""')
                or lines[preferred_position].strip().startswith("'''")
            )
        ):
            # Look for next safe position
            for i in range(preferred_position, len(lines)):
                line = lines[i].strip()
                if (
                    line
                    and not line.startswith("#")
                    and not line.startswith('"""')
                    and not line.startswith("'''")
                ):
                    return i
            # If no safe position found after, try before
            for i in range(preferred_position - 1, -1, -1):
                line = lines[i].strip()
                if (
                    line
                    and not line.startswith("#")
                    and not line.startswith('"""')
                    and not line.startswith("'''")
                ):
                    return i + 1  # Insert after this line

        return preferred_position

    def _insert_annotations_by_ratio(
        self, tree: cst.Module, code: str, ratio: float
    ) -> str:
        lines = code.split("\n")
        total_lines = len(lines)

        # Calculate number of annotations to insert
        num_annotations = max(1, int(total_lines * ratio))

        # Find strategic positions (function definitions, class definitions, etc.)
        strategic_positions = self._find_strategic_positions(tree, code)

        # If no strategic positions found, fall back to general suitable positions
        if not strategic_positions:
            strategic_positions = self._find_suitable_positions(lines)

        # If still no suitable positions, insert at beginning
        if not strategic_positions:
            strategic_positions = [0]

        # Randomly select positions for annotations
        selected_positions = random.sample(
            strategic_positions, min(num_annotations, len(strategic_positions))
        )

        # Sort positions in descending order to insert from bottom to top
        # This prevents position shifts during insertion
        selected_positions.sort(reverse=True)

        # Insert annotations at selected positions
        for position in selected_positions:
            # Generate annotation content as comment block
            annotation_content = self._generate_induction_annotation()
            comment_lines = self._format_as_python_comment(annotation_content)

            # Insert the annotation before the selected line
            for comment_line in reversed(comment_lines):
                lines.insert(position, comment_line)

        return "\n".join(lines)

    def _find_strategic_positions(self, tree: cst.Module, code: str) -> list[int]:
        positions = []

        class StrategicPositionCollector(cst.CSTVisitor):
            def __init__(self):
                self.positions = []

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                # Insert annotation before function definition
                func_code = tree.code_for_node(node)
                line_num = self._get_line_number(func_code, code)
                if line_num > 1:  # Don't insert at very beginning
                    self.positions.append(line_num - 1)

            def visit_ClassDef(self, node: cst.ClassDef) -> None:
                # Insert annotation before class definition
                class_code = tree.code_for_node(node)
                line_num = self._get_line_number(class_code, code)
                if line_num > 1:
                    self.positions.append(line_num - 1)

            def visit_For(self, node: cst.For) -> None:
                # Insert annotation before complex loops
                for_code = tree.code_for_node(node)
                line_num = self._get_line_number(for_code, code)
                if line_num > 1:
                    self.positions.append(line_num - 1)

            def visit_While(self, node: cst.While) -> None:
                # Insert annotation before while loops
                while_code = tree.code_for_node(node)
                line_num = self._get_line_number(while_code, code)
                if line_num > 1:
                    self.positions.append(line_num - 1)

            def visit_If(self, node: cst.If) -> None:
                # Insert annotation before complex if statements
                if_code = tree.code_for_node(node)
                # Only for complex if statements (multiple lines)
                if len(if_code.split("\n")) > 3:
                    line_num = self._get_line_number(if_code, code)
                    if line_num > 1:
                        self.positions.append(line_num - 1)

            def _get_line_number(self, node_code: str, full_code: str) -> int:
                try:
                    return (
                        full_code.find(node_code).count("\n") + 1
                        if node_code in full_code
                        else 1
                    )
                except:
                    return 1

        collector = StrategicPositionCollector()
        tree.visit(collector)

        # Remove duplicates and sort
        positions = sorted(set(collector.positions))
        return positions

    def _find_suitable_positions(self, lines: list[str]) -> list[int]:
        suitable_positions = []
        in_multiline_string = False
        string_delimiter = None

        for i, line in enumerate(lines):
            stripped_line = line.strip()

            # Check for multiline string start/end
            if '"""' in stripped_line or "'''" in stripped_line:
                if not in_multiline_string:
                    in_multiline_string = True
                    string_delimiter = '"""' if '"""' in stripped_line else "'''"
                elif ('"""' in stripped_line and string_delimiter == '"""') or (
                    "'''" in stripped_line and string_delimiter == "'''"
                ):
                    in_multiline_string = False
                    string_delimiter = None
                    continue  # Skip this line too

            # Skip empty lines, existing comments, import statements
            if (
                stripped_line
                and not in_multiline_string
                and not stripped_line.startswith("#")
                and not stripped_line.startswith('"""')
                and not stripped_line.startswith("'''")
                and not stripped_line.startswith("import ")
                and not stripped_line.startswith("from ")
            ):
                suitable_positions.append(i)

        return suitable_positions
