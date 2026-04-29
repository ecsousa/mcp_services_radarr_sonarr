"""Configuration management for Radarr/Sonarr MCP Server."""

import os
import json
import logging
from typing import Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

class NasConfig(BaseModel):
    """NAS/Server configuration."""
    ip: str = "10.0.0.23"
    port: str = "7878"

class RadarrConfig(BaseModel):
    """Radarr configuration."""
    api_key: str = Field(alias="apiKey", default="")
    base_path: str = Field(alias="basePath", default="/api/v3")
    port: str = "7878"
    nas_ip: Optional[str] = None

    @property
    def base_url(self) -> str:
        """Construct the base URL for Radarr."""
        ip = self.nas_ip or "10.0.0.23"
        return f"http://{ip}:{self.port}{self.base_path}"

    class Config:
        populate_by_name = True

class SonarrConfig(BaseModel):
    """Sonarr configuration."""
    api_key: str = Field(alias="apiKey", default="")
    base_path: str = Field(alias="basePath", default="/api/v3")
    port: str = "8989"
    nas_ip: Optional[str] = None

    @property
    def base_url(self) -> str:
        """Construct the base URL for Sonarr."""
        ip = self.nas_ip or "10.0.0.23"
        return f"http://{ip}:{self.port}{self.base_path}"

    class Config:
        populate_by_name = True

class ServerConfig(BaseModel):
    """MCP Server configuration."""
    port: int = 3000

class Config(BaseModel):
    """Main configuration model."""
    nas_config: NasConfig = Field(alias="nasConfig", default_factory=NasConfig)
    radarr_config: RadarrConfig = Field(alias="radarrConfig", default_factory=RadarrConfig)
    sonarr_config: SonarrConfig = Field(alias="sonarrConfig", default_factory=SonarrConfig)
    server_config: ServerConfig = Field(alias="server", default_factory=ServerConfig)

    def __init__(self, **data):
        super().__init__(**data)
        # Propagate NAS IP to service configs if not explicitly set
        if not self.radarr_config.nas_ip:
            self.radarr_config.nas_ip = self.nas_config.ip
        if not self.sonarr_config.nas_ip:
            self.sonarr_config.nas_ip = self.nas_config.ip

    class Config:
        populate_by_name = True

DEFAULT_CONFIG_PATH = 'config.json'

def load_config(config_path: Optional[str] = None) -> Config:
    """Load configuration from file or environment variables."""
    path = config_path or DEFAULT_CONFIG_PATH

    # Try loading from file first
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                data = json.load(f)
                return Config(**data)
        except Exception as e:
            logger.error(f"Error loading config from {path}: {e}")

    # Fallback or override with environment variables
    nas_ip = os.environ.get('NAS_IP', '10.0.0.23')

    config_data = {
        "nasConfig": {
            "ip": nas_ip,
            "port": os.environ.get('RADARR_PORT', '7878')
        },
        "radarrConfig": {
            "apiKey": os.environ.get('RADARR_API_KEY', ''),
            "basePath": os.environ.get('RADARR_BASE_PATH', '/api/v3'),
            "port": os.environ.get('RADARR_PORT', '7878'),
            "nas_ip": nas_ip
        },
        "sonarrConfig": {
            "apiKey": os.environ.get('SONARR_API_KEY', ''),
            "basePath": os.environ.get('SONARR_BASE_PATH', '/api/v3'),
            "port": os.environ.get('SONARR_PORT', '8989'),
            "nas_ip": nas_ip
        },
        "server": {
            "port": int(os.environ.get('MCP_SERVER_PORT', '3000'))
        }
    }

    return Config(**config_data)

def save_config(config: Config, config_path: Optional[str] = None):
    """Save configuration to file."""
    path = config_path or DEFAULT_CONFIG_PATH
    try:
        with open(path, 'w') as f:
            # Use by_alias=True to save keys as expected by other parts of the app
            f.write(config.model_dump_json(indent=2, by_alias=True))
    except Exception as e:
        logger.error(f"Error saving config to {path}: {e}")
        raise
