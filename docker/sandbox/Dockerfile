# ApexAI Dev - .NET Sandbox Build Environment
#
# This container provides a safe, isolated environment for:
# - Compiling C# projects (dotnet build)
# - Running unit tests (dotnet test)
# - Executing Entity Framework migrations
# - Running the application for UI inspection
#
# The AI agents use this container to verify code without
# affecting the host system.

FROM mcr.microsoft.com/dotnet/sdk:8.0 AS sandbox

LABEL maintainer="ApexAI Dev Team"
LABEL description="Isolated .NET build sandbox for ApexAI Dev"

# Install additional tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install EF Core tools globally
RUN dotnet tool install --global dotnet-ef

# Add dotnet tools to PATH
ENV PATH="${PATH}:/root/.dotnet/tools"

# Set working directory
WORKDIR /workspace

# Security: run as non-root user in production
# For now, keep root for dotnet restore compatibility

# Default command: build the project
CMD ["dotnet", "build", "--no-restore"]
