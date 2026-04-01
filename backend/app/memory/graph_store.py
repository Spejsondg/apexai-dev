"""Neo4j graph database integration for code structure analysis.

Stores the Abstract Syntax Tree (AST) of C# projects as a graph,
enabling queries like: "What classes inherit from Controller?"
or "What will break if I remove this interface?"
"""

import logging
from typing import Any

from neo4j import AsyncDriver, AsyncGraphDatabase

from app.config import settings

logger = logging.getLogger(__name__)


class GraphStore:
    """Neo4j-based code graph storage.

    Stores code relationships:
    - Class inheritance hierarchies
    - Interface implementations
    - Method dependencies
    - Namespace structure
    - Dependency injection bindings
    """

    def __init__(self) -> None:
        self._driver: AsyncDriver | None = None

    async def connect(self) -> None:
        """Establish connection to Neo4j."""
        try:
            self._driver = AsyncGraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )
            await self._driver.verify_connectivity()
            logger.info("Connected to Neo4j at %s", settings.neo4j_uri)
        except Exception as e:
            logger.warning("Neo4j not available: %s. Running without graph store.", e)
            self._driver = None

    async def disconnect(self) -> None:
        """Close Neo4j connection."""
        if self._driver:
            await self._driver.close()
            self._driver = None

    @property
    def is_connected(self) -> bool:
        """Check if Neo4j is available."""
        return self._driver is not None

    async def index_class(
        self,
        name: str,
        namespace: str,
        file_path: str,
        base_classes: list[str] | None = None,
        interfaces: list[str] | None = None,
        injected_services: list[str] | None = None,
    ) -> None:
        """Index a C# class and its relationships in the graph."""
        if not self._driver:
            return

        async with self._driver.session() as session:
            await session.run(
                """
                MERGE (c:Class {name: $name})
                SET c.namespace = $namespace,
                    c.file_path = $file_path
                """,
                name=name,
                namespace=namespace,
                file_path=file_path,
            )

            for base in base_classes or []:
                await session.run(
                    """
                    MERGE (c:Class {name: $name})
                    MERGE (b:Class {name: $base})
                    MERGE (c)-[:INHERITS]->(b)
                    """,
                    name=name,
                    base=base,
                )

            for iface in interfaces or []:
                await session.run(
                    """
                    MERGE (c:Class {name: $name})
                    MERGE (i:Interface {name: $iface})
                    MERGE (c)-[:IMPLEMENTS]->(i)
                    """,
                    name=name,
                    iface=iface,
                )

            for service in injected_services or []:
                await session.run(
                    """
                    MERGE (c:Class {name: $name})
                    MERGE (s:Class {name: $service})
                    MERGE (c)-[:INJECTS]->(s)
                    """,
                    name=name,
                    service=service,
                )

    async def index_method(
        self,
        class_name: str,
        method_name: str,
        return_type: str,
        parameters: list[dict[str, str]] | None = None,
        calls: list[str] | None = None,
    ) -> None:
        """Index a method and its call relationships."""
        if not self._driver:
            return

        async with self._driver.session() as session:
            await session.run(
                """
                MERGE (c:Class {name: $class_name})
                MERGE (m:Method {name: $method_name, class: $class_name})
                SET m.return_type = $return_type,
                    m.parameters = $parameters
                MERGE (c)-[:HAS_METHOD]->(m)
                """,
                class_name=class_name,
                method_name=method_name,
                return_type=return_type,
                parameters=str(parameters or []),
            )

            for called_method in calls or []:
                await session.run(
                    """
                    MERGE (m:Method {name: $method_name, class: $class_name})
                    MERGE (t:Method {name: $called_method})
                    MERGE (m)-[:CALLS]->(t)
                    """,
                    method_name=method_name,
                    class_name=class_name,
                    called_method=called_method,
                )

    async def find_dependents(self, class_name: str) -> list[dict[str, Any]]:
        """Find all classes that depend on the given class.

        This is critical for impact analysis before modifications.
        """
        if not self._driver:
            return []

        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (dependent)-[r]->(target:Class {name: $class_name})
                RETURN dependent.name AS name,
                       dependent.file_path AS file_path,
                       type(r) AS relationship
                """,
                class_name=class_name,
            )
            records = [record.data() async for record in result]
            return records

    async def find_inheritance_tree(self, class_name: str) -> list[dict[str, Any]]:
        """Get the full inheritance tree for a class."""
        if not self._driver:
            return []

        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH path = (c:Class {name: $class_name})-[:INHERITS*]->(ancestor)
                RETURN [node IN nodes(path) | node.name] AS chain,
                       length(path) AS depth
                ORDER BY depth
                """,
                class_name=class_name,
            )
            records = [record.data() async for record in result]
            return records

    async def get_class_info(self, class_name: str) -> dict[str, Any] | None:
        """Get detailed information about a class."""
        if not self._driver:
            return None

        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (c:Class {name: $class_name})
                OPTIONAL MATCH (c)-[:INHERITS]->(base)
                OPTIONAL MATCH (c)-[:IMPLEMENTS]->(iface)
                OPTIONAL MATCH (c)-[:INJECTS]->(service)
                OPTIONAL MATCH (c)-[:HAS_METHOD]->(method)
                RETURN c.name AS name,
                       c.namespace AS namespace,
                       c.file_path AS file_path,
                       collect(DISTINCT base.name) AS base_classes,
                       collect(DISTINCT iface.name) AS interfaces,
                       collect(DISTINCT service.name) AS injected_services,
                       collect(DISTINCT method.name) AS methods
                """,
                class_name=class_name,
            )
            record = await result.single()
            if record:
                return record.data()
            return None

    async def clear_project(self) -> None:
        """Clear all nodes and relationships (for re-indexing)."""
        if not self._driver:
            return

        async with self._driver.session() as session:
            await session.run("MATCH (n) DETACH DELETE n")
            logger.info("Cleared all graph data")

    async def get_stats(self) -> dict[str, int]:
        """Get graph database statistics."""
        if not self._driver:
            return {"classes": 0, "interfaces": 0, "methods": 0, "relationships": 0}

        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (c:Class) WITH count(c) AS classes
                MATCH (i:Interface) WITH classes, count(i) AS interfaces
                MATCH (m:Method) WITH classes, interfaces, count(m) AS methods
                MATCH ()-[r]->() WITH classes, interfaces, methods, count(r) AS rels
                RETURN classes, interfaces, methods, rels AS relationships
                """
            )
            record = await result.single()
            if record:
                return record.data()
            return {"classes": 0, "interfaces": 0, "methods": 0, "relationships": 0}
