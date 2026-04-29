"""MCP Server implementation for Radarr and Sonarr."""

import json
import logging
from typing import Optional, List, Dict, Any

from fastmcp import FastMCP

from .config import load_config, Config
from .services.radarr_service import RadarrService
from .services.sonarr_service import SonarrService

logger = logging.getLogger(__name__)

def is_watched_series(title: str, config: Config, sonarr_service: SonarrService) -> bool:
    """Check if a series is watched using available media services."""
    statuses = []

    # Try Jellyfin if configured
    jellyfin_config = getattr(config, 'jellyfin_config', None)
    if jellyfin_config and jellyfin_config.get("baseUrl"):
        try:
            from .services.jellyfin_service import JellyfinService
            jellyfin = JellyfinService(jellyfin_config)
            statuses.append(jellyfin.is_series_watched(title))
        except Exception as e:
            logger.error(f"Jellyfin check failed for {title}: {e}")

    # Try Plex if configured
    plex_config = getattr(config, 'plex_config', None)
    if plex_config and plex_config.get("baseUrl"):
        try:
            from .services.plex_service import PlexService
            plex = PlexService(plex_config)
            statuses.append(plex.is_series_watched(title))
        except Exception as e:
            logger.error(f"Plex check failed for {title}: {e}")

    if statuses:
        return any(statuses)

    # Fallback to Sonarr's own logic
    try:
        # We need the series object to use Sonarr's logic
        results = sonarr_service.lookup_series(title)
        if results:
            return sonarr_service.is_series_watched(results[0])
    except Exception:
        pass

    return False

def is_watched_movie(title: str, config: Config, radarr_service: RadarrService) -> bool:
    """Check if a movie is watched using available media services."""
    statuses = []

    jellyfin_config = getattr(config, 'jellyfin_config', None)
    if jellyfin_config and jellyfin_config.get("baseUrl"):
        try:
            from .services.jellyfin_service import JellyfinService
            jellyfin = JellyfinService(jellyfin_config)
            statuses.append(jellyfin.is_movie_watched(title))
        except Exception as e:
            logger.error(f"Jellyfin movie check failed for {title}: {e}")

    plex_config = getattr(config, 'plex_config', None)
    if plex_config and plex_config.get("baseUrl"):
        try:
            from .services.plex_service import PlexService
            plex = PlexService(plex_config)
            statuses.append(plex.is_movie_watched(title))
        except Exception as e:
            logger.error(f"Plex movie check failed for {title}: {e}")

    if statuses:
        return any(statuses)

    return False

class RadarrSonarrMCPServer:
    """MCP Server for Radarr and Sonarr."""

    def __init__(self, config_path: Optional[str] = None):
        """Initialize the server with configuration."""
        self.config = load_config(config_path)
        self.server = FastMCP(
            name="radarr-sonarr-mcp-server",
            description="MCP Server for Radarr and Sonarr media management"
        )
        self.radarr_service = RadarrService(self.config.radarr_config)
        self.sonarr_service = SonarrService(self.config.sonarr_config)
        self._register_tools()
        self._register_resources()

    def _register_tools(self):
        """Register MCP tools."""

        @self.server.tool()
        def get_available_movies(year: Optional[int] = None,
                                 downloaded: Optional[bool] = None,
                                 watched: Optional[bool] = None,
                                 actors: Optional[str] = None) -> str:
            """Get a list of available movies with optional filters."""
            all_movies = self.radarr_service.get_all_movies()
            filtered_movies = all_movies

            if year is not None:
                filtered_movies = [m for m in filtered_movies if m.year == year]

            if downloaded is not None:
                filtered_movies = [m for m in filtered_movies if m.has_file == downloaded]

            if watched is not None:
                filtered_movies = [
                    m for m in filtered_movies
                    if is_watched_movie(m.title, self.config, self.radarr_service) == watched
                ]

            if actors:
                filtered_movies = [
                    m for m in filtered_movies
                    if m.data.get("credits") and any(
                        actors.lower() in cast.get("name", "").lower()
                        for cast in m.data.get("credits", {}).get("cast", [])
                    )
                ]

            results = {
                "count": len(filtered_movies),
                "movies": [
                    {
                        "id": m.id,
                        "title": m.title,
                        "year": m.year,
                        "overview": m.overview,
                        "hasFile": m.has_file,
                        "status": m.status,
                        "genres": m.genres,
                        "watched": is_watched_movie(m.title, self.config, self.radarr_service)
                    }
                    for m in filtered_movies
                ]
            }
            return json.dumps(results)

        @self.server.tool()
        def lookup_movie(term: str) -> str:
            """Search for a movie by title."""
            results = self.radarr_service.lookup_movie(term)
            return json.dumps({
                "count": len(results),
                "movies": [{"id": m.id, "title": m.title, "year": m.year} for m in results]
            })

        @self.server.tool()
        def get_available_series(year: Optional[int] = None,
                                 downloaded: Optional[bool] = None,
                                 watched: Optional[bool] = None,
                                 actors: Optional[str] = None) -> str:
            """Get a list of available TV series with optional filters."""
            all_series = self.sonarr_service.get_all_series()
            filtered_series = all_series

            if year is not None:
                filtered_series = [s for s in filtered_series if s.year == year]

            if downloaded is not None:
                filtered_series = [
                    s for s in filtered_series
                    if (s.statistics and s.statistics.episode_file_count > 0) == downloaded
                ]

            if watched is not None:
                filtered_series = [
                    s for s in filtered_series
                    if is_watched_series(s.title, self.config, self.sonarr_service) == watched
                ]

            if actors:
                filtered_series = [
                    s for s in filtered_series
                    if s.data.get("credits") and any(
                        actors.lower() in cast.get("name", "").lower()
                        for cast in s.data.get("credits", {}).get("cast", [])
                    )
                ]

            results = {
                "count": len(filtered_series),
                "series": [
                    {
                        "id": s.id,
                        "title": s.title,
                        "year": s.year,
                        "overview": s.overview,
                        "status": s.status,
                        "network": s.network,
                        "genres": s.genres,
                        "watched": is_watched_series(s.title, self.config, self.sonarr_service)
                    }
                    for s in filtered_series
                ]
            }
            return json.dumps(results)

        @self.server.tool()
        def lookup_series(term: str) -> str:
            """Search for a TV series by title."""
            results = self.sonarr_service.lookup_series(term)
            return json.dumps({
                "count": len(results),
                "series": [{"id": s.id, "title": s.title, "year": s.year} for s in results]
            })

        @self.server.tool()
        def get_series_episodes(series_id: int) -> str:
            """Get episodes for a specific series."""
            episodes = self.sonarr_service.get_episodes(series_id)
            return json.dumps({
                "count": len(episodes),
                "episodes": [
                    {
                        "id": e.id,
                        "season": e.season_number,
                        "number": e.episode_number,
                        "title": e.title,
                        "hasFile": e.has_file
                    }
                    for e in episodes
                ]
            })

    def _register_resources(self):
        """Register MCP resources."""

        @self.server.resource("http://example.com/movies")
        def movies() -> Dict[str, Any]:
            """Browse all available movies."""
            all_movies = self.radarr_service.get_all_movies()
            return {
                "count": len(all_movies),
                "movies": [{"id": m.id, "title": m.title, "year": m.year} for m in all_movies]
            }

        @self.server.resource("http://example.com/series")
        def series() -> Dict[str, Any]:
            """Browse all available TV series."""
            all_series = self.sonarr_service.get_all_series()
            return {
                "count": len(all_series),
                "series": [{"id": s.id, "title": s.title, "year": s.year} for s in all_series]
            }

    def start(self):
        """Start the MCP server."""
        port = self.config.server_config.port
        logger.info(f"Starting Radarr-Sonarr MCP Server on port {port}")
        self.server.run()

def create_server(config_path: Optional[str] = None) -> RadarrSonarrMCPServer:
    """Factory function to create the MCP server."""
    return RadarrSonarrMCPServer(config_path)

if __name__ == "__main__":
    server = create_server()
    server.start()
