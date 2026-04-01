"""Project indexer - scans and indexes C# projects into memory systems.

Walks the project directory, parses all .cs files with Tree-sitter,
and stores the results in Neo4j (graph) and ChromaDB (vectors).
"""

import logging
from pathlib import Path

from app.memory.graph_store import GraphStore
from app.memory.vector_store import VectorStore
from app.models.schemas import ProjectInfo
from app.services.parser import CSharpParser

logger = logging.getLogger(__name__)


class ProjectIndexer:
    """Indexes a C# project into the memory systems."""

    EXCLUDED_DIRS = {
        "bin", "obj", "node_modules", ".git", ".vs",
        "packages", "TestResults", "wwwroot/lib",
    }

    def __init__(
        self,
        graph_store: GraphStore,
        vector_store: VectorStore,
    ) -> None:
        self._graph = graph_store
        self._vector = vector_store
        self._parser = CSharpParser()

    async def index_project(self, project_root: str) -> ProjectInfo:
        """Index an entire C# project.

        Walks all .cs files, parses them, and stores:
        - Class/interface structure in Neo4j
        - Code fragments in ChromaDB for semantic search
        """
        root = Path(project_root)
        if not root.exists():
            raise FileNotFoundError(f"Project root not found: {project_root}")

        info = ProjectInfo(
            name=root.name,
            root_path=str(root),
        )

        cs_files = list(self._find_cs_files(root))
        info.total_files = len(cs_files)
        logger.info("Indexing %d C# files in %s", len(cs_files), project_root)

        for file_path in cs_files:
            try:
                await self._index_file(str(file_path))
            except Exception as e:
                logger.warning("Failed to index %s: %s", file_path, e)

        # Collect stats
        if self._graph.is_connected:
            stats = await self._graph.get_stats()
            info.total_classes = stats.get("classes", 0)
            info.total_methods = stats.get("methods", 0)

        info.indexed = True
        logger.info(
            "Indexing complete: %d files, %d classes, %d methods",
            info.total_files,
            info.total_classes,
            info.total_methods,
        )

        return info

    async def _index_file(self, file_path: str) -> None:
        """Index a single C# file."""
        classes = self._parser.parse_file(file_path)

        for cls in classes:
            # Store in graph database
            if self._graph.is_connected:
                await self._graph.index_class(
                    name=cls.name,
                    namespace=cls.namespace,
                    file_path=file_path,
                    base_classes=cls.base_classes,
                    interfaces=cls.interfaces,
                    injected_services=cls.injected_services,
                )

                for method in cls.methods:
                    await self._graph.index_method(
                        class_name=cls.name,
                        method_name=method.name,
                        return_type=method.return_type,
                        parameters=method.parameters,
                    )

            # Store in vector database
            if self._vector.is_connected:
                # Store full class
                class_text = Path(file_path).read_text(encoding="utf-8")
                await self._vector.add_code_fragment(
                    fragment_id=f"{cls.namespace}.{cls.name}",
                    code=class_text,
                    file_path=file_path,
                    class_name=cls.name,
                    description=(
                        f"Class {cls.name} in namespace {cls.namespace}. "
                        f"Inherits: {', '.join(cls.base_classes)}. "
                        f"Implements: {', '.join(cls.interfaces)}. "
                        f"Methods: {', '.join(m.name for m in cls.methods)}."
                    ),
                )

                # Store individual methods
                for method in cls.methods:
                    if method.body_text:
                        await self._vector.add_code_fragment(
                            fragment_id=f"{cls.namespace}.{cls.name}.{method.name}",
                            code=method.body_text,
                            file_path=file_path,
                            class_name=cls.name,
                            method_name=method.name,
                            description=(
                                f"Method {method.name} in class {cls.name}. "
                                f"Returns: {method.return_type}."
                            ),
                        )

    def _find_cs_files(self, root: Path) -> list[Path]:
        """Find all .cs files, excluding build artifacts."""
        files: list[Path] = []
        for path in root.rglob("*.cs"):
            if not any(excluded in path.parts for excluded in self.EXCLUDED_DIRS):
                files.append(path)
        return files

    async def reindex_file(self, file_path: str) -> None:
        """Re-index a single file (after modification)."""
        # Remove old data
        if self._vector.is_connected:
            await self._vector.delete_by_file(file_path)

        # Re-index
        await self._index_file(file_path)
        logger.info("Re-indexed: %s", file_path)
