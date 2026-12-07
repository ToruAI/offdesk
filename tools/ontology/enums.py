from enum import StrEnum


class TYPES(StrEnum):
    COMPANY = 'company'
    DEPARTMENT = 'department'
    PERSON = 'person'
    PROCESS = 'process'
    SYSTEM = 'system'
    SERVICE = 'service'
    METRIC = 'metric'
    MONEY_FLOW = 'money_flow'
    PROBLEM = 'problem'
    SOLUTION = 'solution'
    TRIAL = 'trial'
    SOURCE = 'source'
    VALUE = 'value'


class RELATIONS(StrEnum):
    PART_OF = 'PART_OF'
    WORKS_IN = 'WORKS_IN'
    OWNS = 'OWNS'
    DECIDES_ON = 'DECIDES_ON'
    USES = 'USES'
    FEEDS = 'FEEDS'
    DELIVERS = 'DELIVERS'
    MEASURES = 'MEASURES'
    FROM = 'FROM'
    TO = 'TO'
    AFFECTS = 'AFFECTS'
    CAUSED_BY = 'CAUSED_BY'
    ADDRESSES = 'ADDRESSES'
    TESTS = 'TESTS'
    SOURCED_FROM = 'SOURCED_FROM'
    HAS_VALUE = 'HAS_VALUE'
