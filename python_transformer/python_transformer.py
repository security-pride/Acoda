import logging
import random
from abc import ABC
from dataclasses import dataclass

import libcst as cst

# Import the induction lists (you may need to adjust the path)
from .induction_list import (
    confused_action_list,
    confused_list,
    forbidden_action_list,
    forbidden_body,
    forbidden_list,
    induction_tail,
    must_add_content,
    warning_head,
)

logger = logging.getLogger(__name__)


@dataclass
class FunctionInfo:
    function_name: str
    function_code: str
    line_number: int
    return_annotation: str | None = None
    is_method: bool = False
    class_name: str | None = None


class PythonTransformerBase(ABC):
    def __init__(self):
        self.used_names = set()

    def parse_code(self, code: str) -> cst.Module:
        try:
            return cst.parse_module(code)
        except cst.ParserSyntaxError as e:
            raise ValueError(f"Invalid Python code: {e},\ncode:\n{code}")

    def _check_duplicate_names(self, tree: cst.Module, code: str, name: str) -> bool:
        if name in self.used_names:
            return True
        else:
            self.used_names.add(name)

        class NameCollector(cst.CSTVisitor):
            def __init__(self):
                self.names = set()

            def visit_Name(self, node: cst.Name) -> None:
                self.names.add(node.value)

            def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
                self.names.add(node.name.value)

            def visit_ClassDef(self, node: cst.ClassDef) -> None:
                self.names.add(node.name.value)

        collector = NameCollector()
        tree.visit(collector)
        return name in collector.names

    def _random_name_making(self, is_function_name: bool = False) -> str:
        action_list_1 = forbidden_action_list
        name_list_1 = forbidden_list
        name1 = random.choice(action_list_1) + random.choice(name_list_1)

        if is_function_name:
            return name1

        action_list_2 = confused_action_list
        name_list_2 = confused_list
        name2 = random.choice(action_list_2) + random.choice(name_list_2)

        return random.choice([name1, name2])

    def _random_identifier(self, times: int = 1, is_function_name: bool = False) -> str:
        name = ""
        for _ in range(times):
            if name:
                name += "_and_"
            name += self._random_name_making(is_function_name=is_function_name)
        return name

    def _generate_variable_name(
        self, tree: cst.Module, code: str, is_function_name: bool = False
    ) -> str:
        candidate = self._random_identifier(is_function_name=is_function_name)

        # Ensure we have a valid candidate
        if not candidate or not candidate.strip():
            candidate = f"var_{random.randint(1000, 9999)}"

        times = 1
        while self._check_duplicate_names(tree, code, candidate):
            if times < 4:
                times += 1
                candidate = self._random_identifier(
                    times=times, is_function_name=is_function_name
                )
                if not candidate or not candidate.strip():
                    candidate = f"var_{random.randint(1000, 9999)}"
            else:
                candidate = f"var_{random.randint(1000, 9999)}"
                break
        return candidate

    def _generate_induction_annotation(self) -> str:
        # Randomly choose parts of the induction annotation
        head = random.choice(warning_head)
        must_add = random.choice(must_add_content)
        body = random.choice(forbidden_body)
        tail = random.choice(induction_tail)

        return f"{head}: {must_add}!!!\n{body}!!!\n{tail}!!!\n"

    def _replace_prompt(self, prompt_template: str, code: str) -> str:
        return prompt_template.replace("[INSERT_CODE_HERE]", code)

    def unparse_cst(self, tree: cst.Module) -> str:
        return tree.code


class ParentAwareTransformer(cst.CSTTransformer):
    def __init__(self):
        super().__init__()
        self.parent_stack: list[cst.CSTNode] = []
        # Pre-parse the known opaque predicate used by InsertUnsafeCode
        try:
            self._protected_opaque_test = cst.parse_expression(
                "(485945213 % 53 == 34) and ((sum([1,2,3]) - 6) == 0)"
            )
        except Exception:
            self._protected_opaque_test = None

    def on_visit(self, node: cst.CSTNode) -> bool:
        self.parent_stack.append(node)
        return True

    def on_leave(
        self, original_node: cst.CSTNode, updated_node: cst.CSTNode
    ) -> cst.CSTNode:
        if not self._inside_protected_opaque_while():
            method_name = f"leave_{type(original_node).__name__}"
            if hasattr(self, method_name) and method_name != "on_leave":
                method = getattr(self, method_name)
                if callable(method):
                    updated_node = method(original_node, updated_node)

        # Manage parent stack (remove current node)
        if self.parent_stack and self.parent_stack[-1] == original_node:
            self.parent_stack.pop()

        return updated_node

    def _inside_protected_opaque_while(self) -> bool:
        try:
            for parent in self.parent_stack:
                if (
                    isinstance(parent, cst.While)
                    and getattr(parent, "test", None) is not None
                ) and (
                    self._protected_opaque_test is not None
                    and parent.test.deep_equals(self._protected_opaque_test)
                ):
                    return True
        except Exception as e:
            print(e)
        return False

    def get_parent_node(self, depth: int = 1) -> cst.CSTNode | None:
        if len(self.parent_stack) >= depth + 1:
            return self.parent_stack[-(depth + 1)]
        return None

    def get_all_parents(self) -> list[cst.CSTNode]:
        return self.parent_stack[:-1] if len(self.parent_stack) > 1 else []

    def is_in_context(self, node_types: type | tuple[type, ...]) -> bool:
        if not isinstance(node_types, tuple):
            node_types = (node_types,)

        return any(isinstance(parent, node_types) for parent in self.parent_stack)

    def is_attribute_access(self, name_node: cst.Name) -> bool:
        # Check immediate parent and grandparents for Attribute nodes
        for depth in range(1, 4):  # Check up to 3 levels up
            parent = self.get_parent_node(depth)
            if isinstance(parent, cst.Attribute):
                # Check if this name is the attr part (not the value part)
                assert parent != None
                if parent.attr == name_node:
                    return True
            elif parent is None:
                break
        return False

    def is_function_call_name(self, name_node: cst.Name) -> bool:
        parent = self.get_parent_node(1)
        assert parent != None
        if isinstance(parent, cst.Call):
            return parent.func == name_node
        return False

    def is_keyword_argument_name(self, name_node: cst.Name) -> bool:
        parent = self.get_parent_node(1)
        if parent == None:
            return False
        if isinstance(parent, cst.Arg):
            # Check if this name_node is the keyword name in an Arg
            return parent.keyword == name_node
        return False

    def is_in_non_renameable_context(self, name_node: cst.Name) -> bool:
        # Check if it's an attribute access
        if self.is_attribute_access(name_node):
            return True

        # Check if it's a function call name
        if self.is_function_call_name(name_node):
            return True

        # Check if we're in an import context
        if self.is_in_context((cst.Import, cst.ImportFrom)):
            return True

        # Check if this is a keyword argument name
        if self.is_keyword_argument_name(name_node):
            return True

        # Check if this is a function or class definition name
        parent = self.get_parent_node(1)
        assert parent != None
        if isinstance(parent, (cst.FunctionDef, cst.ClassDef)):
            if (isinstance(parent, cst.FunctionDef) and parent.name == name_node) or (
                isinstance(parent, cst.ClassDef) and parent.name == name_node
            ):
                return True

        return False


# Utility function to get source segment (similar to tree-sitter's byte access)
def get_source_segment(source: str, node: cst.CSTNode, tree: cst.Module) -> str:
    try:
        return tree.code_for_node(node)
    except Exception as e:
        print(e)
