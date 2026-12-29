"""hqbi: thin Python glue for the Wisconsin hospital readmissions BI project.

Python downloads, lands raw data, runs SQL files in order, and exports. All cleaning and
business logic lives in T-SQL under sql/ (BUILD_SPEC §0 rule 7).
"""

__version__ = "0.1.0"
