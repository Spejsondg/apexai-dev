"""C# code parser using Tree-sitter.

Parses C# source files into structured AST data that can be stored
in the Neo4j graph database. Extracts classes, interfaces, methods,
inheritance, and dependency injection relationships.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

import tree_sitter_c_sharp as tscsharp
from tree_sitter import Language, Node, Parser

logger = logging.getLogger(__name__)

CS_LANGUAGE = Language(tscsharp.language())


@dataclass
class MethodInfo:
    """Extracted method information."""

    name: str
    return_type: str
    parameters: list[dict[str, str]] = field(default_factory=list)
    body_text: str = ""
    line_start: int = 0
    line_end: int = 0


@dataclass
class ClassInfo:
    """Extracted class/interface information."""

    name: str
    namespace: str
    file_path: str
    kind: str = "class"  # class, interface, record, struct
    base_classes: list[str] = field(default_factory=list)
    interfaces: list[str] = field(default_factory=list)
    injected_services: list[str] = field(default_factory=list)
    methods: list[MethodInfo] = field(default_factory=list)
    properties: list[str] = field(default_factory=list)
    using_directives: list[str] = field(default_factory=list)
    line_start: int = 0
    line_end: int = 0


class CSharpParser:
    """Tree-sitter based C# parser for code analysis."""

    def __init__(self) -> None:
        self._parser = Parser(CS_LANGUAGE)

    def parse_file(self, file_path: str) -> list[ClassInfo]:
        """Parse a C# file and extract structural information."""
        path = Path(file_path)
        if not path.exists() or not path.suffix == ".cs":
            return []

        source = path.read_bytes()
        tree = self._parser.parse(source)
        return self._extract_classes(tree.root_node, file_path, source)

    def parse_source(self, source: str, file_path: str = "<inline>") -> list[ClassInfo]:
        """Parse C# source code string."""
        source_bytes = source.encode("utf-8")
        tree = self._parser.parse(source_bytes)
        return self._extract_classes(tree.root_node, file_path, source_bytes)

    def _extract_classes(
        self, root: Node, file_path: str, source: bytes
    ) -> list[ClassInfo]:
        """Extract all class/interface definitions from the AST."""
        classes: list[ClassInfo] = []
        namespace = self._find_namespace(root, source)
        usings = self._find_usings(root, source)

        type_nodes = [
            "class_declaration",
            "interface_declaration",
            "record_declaration",
            "struct_declaration",
        ]

        for node in self._walk_tree(root):
            if node.type in type_nodes:
                class_info = self._parse_class_node(node, namespace, file_path, source)
                class_info.using_directives = usings
                classes.append(class_info)

        return classes

    def _parse_class_node(
        self, node: Node, namespace: str, file_path: str, source: bytes
    ) -> ClassInfo:
        """Parse a single class/interface declaration node."""
        kind_map = {
            "class_declaration": "class",
            "interface_declaration": "interface",
            "record_declaration": "record",
            "struct_declaration": "struct",
        }

        name = ""
        base_classes: list[str] = []
        interfaces: list[str] = []
        injected: list[str] = []
        methods: list[MethodInfo] = []
        properties: list[str] = []

        name_node = node.child_by_field_name("name")
        if name_node:
            name = self._node_text(name_node, source)

        # Extract base types (base_list is a child node, not a field)
        for child in node.children:
            if child.type == "base_list":
                for base_child in child.children:
                    if base_child.type in (
                        "identifier", "generic_name", "qualified_name",
                    ):
                        type_name = self._node_text(base_child, source)
                        if type_name.startswith("I") and type_name[1:2].isupper():
                            interfaces.append(type_name)
                        else:
                            base_classes.append(type_name)
                break

        # Extract methods, constructors, and properties
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type == "method_declaration":
                    method = self._parse_method(child, source)
                    methods.append(method)
                elif child.type == "constructor_declaration":
                    injected.extend(self._extract_constructor_injections(child, source))
                elif child.type == "property_declaration":
                    prop_name_node = child.child_by_field_name("name")
                    if prop_name_node:
                        properties.append(self._node_text(prop_name_node, source))

        return ClassInfo(
            name=name,
            namespace=namespace,
            file_path=file_path,
            kind=kind_map.get(node.type, "class"),
            base_classes=base_classes,
            interfaces=interfaces,
            injected_services=injected,
            methods=methods,
            properties=properties,
            line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1,
        )

    def _parse_method(self, node: Node, source: bytes) -> MethodInfo:
        """Parse a method declaration."""
        name = ""
        return_type = ""
        parameters: list[dict[str, str]] = []

        name_node = node.child_by_field_name("name")
        if name_node:
            name = self._node_text(name_node, source)

        returns_node = node.child_by_field_name("returns")
        if returns_node:
            return_type = self._node_text(returns_node, source)

        params_node = node.child_by_field_name("parameters")
        if params_node:
            for param in params_node.children:
                if param.type == "parameter":
                    p_type_node = param.child_by_field_name("type")
                    p_name_node = param.child_by_field_name("name")
                    if p_type_node and p_name_node:
                        parameters.append(
                            {
                                "type": self._node_text(p_type_node, source),
                                "name": self._node_text(p_name_node, source),
                            }
                        )

        body = node.child_by_field_name("body")
        body_text = self._node_text(body, source) if body else ""

        return MethodInfo(
            name=name,
            return_type=return_type,
            parameters=parameters,
            body_text=body_text,
            line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1,
        )

    def _extract_constructor_injections(self, node: Node, source: bytes) -> list[str]:
        """Extract dependency injection types from constructor parameters."""
        injected: list[str] = []
        params_node = node.child_by_field_name("parameters")
        if params_node:
            for param in params_node.children:
                if param.type == "parameter":
                    type_node = param.child_by_field_name("type")
                    if type_node:
                        type_name = self._node_text(type_node, source)
                        injected.append(type_name)
        return injected

    def _find_namespace(self, root: Node, source: bytes) -> str:
        """Find the namespace declaration."""
        for node in self._walk_tree(root):
            if node.type in ("namespace_declaration", "file_scoped_namespace_declaration"):
                name_node = node.child_by_field_name("name")
                if name_node:
                    return self._node_text(name_node, source)
        return ""

    def _find_usings(self, root: Node, source: bytes) -> list[str]:
        """Find all using directives."""
        usings: list[str] = []
        for node in root.children:
            if node.type == "using_directive":
                usings.append(self._node_text(node, source).rstrip(";"))
        return usings

    def _walk_tree(self, node: Node) -> list[Node]:
        """Recursively walk all nodes in the tree."""
        nodes = [node]
        for child in node.children:
            nodes.extend(self._walk_tree(child))
        return nodes

    def _node_text(self, node: Node, source: bytes) -> str:
        """Get the text content of a node."""
        return source[node.start_byte : node.end_byte].decode("utf-8")
