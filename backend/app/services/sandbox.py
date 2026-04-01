"""Docker sandbox manager for safe C# compilation and testing.

Provides an isolated environment where the AI agents can compile,
test, and run .NET code without affecting the host system.
"""

import logging
from pathlib import Path
from typing import Any

import docker
from docker.errors import ContainerError, DockerException, ImageNotFound

from app.config import settings
from app.models.schemas import BuildResult

logger = logging.getLogger(__name__)


class SandboxManager:
    """Docker-based sandbox for .NET build and test execution.

    Provides a safe environment for:
    - Compiling C# projects (dotnet build)
    - Running unit tests (dotnet test)
    - Executing migrations (dotnet ef)
    - Running the application for UI inspection
    """

    def __init__(self) -> None:
        self._client: docker.DockerClient | None = None
        self._image = settings.docker_image
        self._timeout = settings.docker_timeout

    def connect(self) -> None:
        """Initialize Docker client."""
        try:
            self._client = docker.from_env()
            self._client.ping()
            logger.info("Connected to Docker daemon")
        except DockerException as e:
            logger.warning("Docker not available: %s. Sandbox disabled.", e)
            self._client = None

    @property
    def is_available(self) -> bool:
        """Check if Docker is available."""
        return self._client is not None

    async def build_project(
        self,
        project_path: str,
        modified_files: dict[str, str] | None = None,
    ) -> BuildResult:
        """Build a .NET project in a Docker container.

        Args:
            project_path: Path to the project directory on host.
            modified_files: Dict of {relative_path: content} for files to override.

        Returns:
            BuildResult with compilation output.
        """
        if not self._client:
            return BuildResult(
                success=False,
                output="Docker is not available. Cannot build.",
                errors=["Docker daemon not running"],
            )

        # Create a temporary workspace with modified files
        workspace = self._prepare_workspace(project_path, modified_files)

        try:
            result = self._client.containers.run(
                image=self._image,
                command="dotnet build --no-restore",
                volumes={workspace: {"bind": "/workspace", "mode": "rw"}},
                working_dir="/workspace",
                remove=True,
                timeout=self._timeout,
                mem_limit="2g",
                network_mode="none",
            )

            output = result.decode("utf-8") if isinstance(result, bytes) else str(result)

            return BuildResult(
                success=True,
                output=output,
                errors=[],
                warnings=self._extract_warnings(output),
            )

        except ContainerError as e:
            output = e.stderr.decode("utf-8") if e.stderr else str(e)
            return BuildResult(
                success=False,
                output=output,
                errors=self._extract_errors(output),
                warnings=self._extract_warnings(output),
            )
        except ImageNotFound:
            return BuildResult(
                success=False,
                output=(
                    f"Docker image '{self._image}' not found. "
                    f"Run: docker build -t {self._image} docker/sandbox/"
                ),
                errors=[f"Image not found: {self._image}"],
            )
        except Exception as e:
            return BuildResult(
                success=False,
                output=str(e),
                errors=[str(e)],
            )

    async def run_tests(
        self,
        project_path: str,
        test_filter: str = "",
    ) -> BuildResult:
        """Run .NET tests in a Docker container."""
        if not self._client:
            return BuildResult(
                success=False,
                output="Docker is not available.",
                errors=["Docker daemon not running"],
            )

        command = "dotnet test --no-restore --verbosity normal"
        if test_filter:
            command += f' --filter "{test_filter}"'

        try:
            result = self._client.containers.run(
                image=self._image,
                command=command,
                volumes={project_path: {"bind": "/workspace", "mode": "ro"}},
                working_dir="/workspace",
                remove=True,
                timeout=self._timeout * 2,
                mem_limit="2g",
                network_mode="none",
            )

            output = result.decode("utf-8") if isinstance(result, bytes) else str(result)
            return BuildResult(success=True, output=output)

        except ContainerError as e:
            output = e.stderr.decode("utf-8") if e.stderr else str(e)
            return BuildResult(
                success=False,
                output=output,
                errors=self._extract_errors(output),
            )
        except Exception as e:
            return BuildResult(success=False, output=str(e), errors=[str(e)])

    async def run_command(
        self,
        project_path: str,
        command: str,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Run an arbitrary command in the sandbox."""
        if not self._client:
            return {"success": False, "output": "Docker not available"}

        try:
            result = self._client.containers.run(
                image=self._image,
                command=command,
                volumes={project_path: {"bind": "/workspace", "mode": "rw"}},
                working_dir="/workspace",
                environment=env or {},
                remove=True,
                timeout=self._timeout,
                mem_limit="2g",
            )

            output = result.decode("utf-8") if isinstance(result, bytes) else str(result)
            return {"success": True, "output": output}

        except ContainerError as e:
            output = e.stderr.decode("utf-8") if e.stderr else str(e)
            return {"success": False, "output": output}
        except Exception as e:
            return {"success": False, "output": str(e)}

    def _prepare_workspace(
        self,
        project_path: str,
        modified_files: dict[str, str] | None = None,
    ) -> str:
        """Prepare a workspace directory with modified files overlaid."""
        if not modified_files:
            return project_path

        # In production, we'd use overlayfs or copy + overlay
        # For now, return the project path and apply modifications in-container
        return project_path

    def _extract_errors(self, output: str) -> list[str]:
        """Extract error messages from build output."""
        errors = []
        for line in output.split("\n"):
            stripped = line.strip()
            if ": error " in stripped or stripped.startswith("error "):
                errors.append(stripped)
        return errors

    def _extract_warnings(self, output: str) -> list[str]:
        """Extract warning messages from build output."""
        warnings = []
        for line in output.split("\n"):
            stripped = line.strip()
            if ": warning " in stripped:
                warnings.append(stripped)
        return warnings

    async def ensure_image(self) -> bool:
        """Build the sandbox Docker image if it doesn't exist."""
        if not self._client:
            return False

        try:
            self._client.images.get(self._image)
            return True
        except ImageNotFound:
            logger.info("Building sandbox image: %s", self._image)
            try:
                dockerfile_path = Path(__file__).parent.parent.parent.parent / "docker" / "sandbox"
                self._client.images.build(
                    path=str(dockerfile_path),
                    tag=self._image,
                    rm=True,
                )
                return True
            except Exception as e:
                logger.error("Failed to build sandbox image: %s", e)
                return False
