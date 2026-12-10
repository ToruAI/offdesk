from enum import StrEnum


class TYPES(StrEnum):
    ENTITY = 'Entity'
    DATA_SOURCE = 'DataSource'
    PROBLEM = 'problem'
    SOLUTION = 'solution'
    TRIAL = 'trial'
    SOURCE = 'source'
    VALUE = 'value'


class RELATIONS(StrEnum):
    STEMS_FROM = 'STEMS_FROM'
    PART_OF = 'PART_OF'
    JOINS = 'JOINS'
    FROM = 'FROM'
    TO = 'TO'
    WORKS_IN = 'WORKS_IN'
    OWNS = 'OWNS'
    DECIDES_ON = 'DECIDES_ON'
    USES = 'USES'
    FEEDS = 'FEEDS'
    DELIVERS = 'DELIVERS'
    MEASURES = 'MEASURES'
    AFFECTS = 'AFFECTS'
    CAUSED_BY = 'CAUSED_BY'
    ADDRESSES = 'ADDRESSES'
    TESTS = 'TESTS'
    SOURCED_FROM = 'SOURCED_FROM'
    HAS_VALUE = 'HAS_VALUE'
