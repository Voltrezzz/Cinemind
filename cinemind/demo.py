"""Fictional development data, not TMDB records."""
from .models import Movie


DEMO_MOVIES = [
    Movie(-1, "The Last Signal", "A radio engineer hears a transmission from tomorrow.",
          2024, 8.3, 890, None, ("Science Fiction", "Thriller"), "demo"),
    Movie(-2, "Paper Moons", "Two strangers rebuild an abandoned cinema by the sea.",
          2021, 7.6, 430, None, ("Drama", "Romance"), "demo"),
    Movie(-3, "Midnight Archive", "An archivist discovers a forgotten city beneath the library.",
          2025, 8.1, 710, None, ("Mystery", "Thriller"), "demo"),
    Movie(-4, "Beyond the Dunes", "A cartographer crosses a desert with a map that changes at night.",
          2023, 7.8, 650, None, ("Adventure", "Science Fiction"), "demo"),
    Movie(-5, "Blue Hour", "A photographer tries to reconnect with his family over one summer.",
          2020, 7.2, 280, None, ("Drama",), "demo"),
    Movie(-6, "Runway Zero", "A mechanic and a runaway pilot race to deliver a vital message.",
          2022, 6.9, 390, None, ("Action", "Adventure"), "demo"),
]
