"""Fact extraction from the inventory and the analysis (SPECIFICATION.md Section 4.2).

Fact modules are pure functions of already-collected data. They never access the file
system: all repository content reaches them through ``analysis.py`` and ``FileReader``.
"""
