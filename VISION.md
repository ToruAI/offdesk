# Vision

Where the FDE framework is going and why. This page is the direction, not a description of what the code does today; `README.md` and `AGENTS.md` describe today.

## The problem it solves

A company asks for help and names a problem. Often that is not the real one: the real problem shows up only after time spent with the people, the processes and the data. Work at that stage has no scope yet, and it cannot have one, because finding the scope is the work.

The framework is for exactly that stage: working at the client, live, on site or online, before anyone knows what should be built. Its job is to **define the problems** and **pin each one to value**: how often it happens, how much of it there is, and what it costs. What it costs is the most important question. Problems are connected to each other, and the framework keeps those connections.

The forward deployed engineer (FDE) is the channel through which knowledge about the company is collected and passed on. The agent keeps track of what is already known at the current stage, what is still missing, and what to ask next.

## Who uses it

1. **An FDE working for a client.** An engineer from outside enters the company, runs the visits and builds the model together with the agent.
2. **A problem solver inside their own company.** A programmer or IT person takes the framework, starts collecting what they have access to, and works out on their own how the company runs, where it hurts most right now and how that could be solved. They can then build on Steering Center or do something else with the result.

Both must be able to start with little setup. The framework itself is written in English; the language and the units of a client model are chosen when the client is initialised.

## The path, in order

1. **Opening a client.** The first meeting initialises the project. The goal is to collect as much as possible about the company for the moment we are in: conversations, interviews, documents, a first outline of the company. The agent checks whether the outline is complete enough to move on, and asks.
2. **Defining the problems.** What the problems are, where we see them, how they could be addressed. A statement from the client is a lead, not the answer. Each problem gets its value: how often, how much, what it costs.
3. **Building.** The FDE starts building for the client. What the framework collected becomes the basis for the ontology in the client's Steering Center, where the client uses it.
4. **Ongoing work.** The framework keeps finding and locating new problems while Steering Center is in use. The two exchange data continuously and must not overwrite each other.

## A company that already has Steering Center

When the FDE enters a company with a working panel, the description of the company is taken from the panel as it is; the framework adds problems and hypotheses on top of it.

Meetings there are no longer about accepting finished work. They are about new things. What is said in the meeting must refer easily to what already exists in the panel, so that a hypothesis can be confirmed or rejected on data during the conversation.

## Principles

- **Soft where the work happens.** The model must be quick to change. This is a place for prototyping: something useful appears here and now, in the meeting. The working form is Markdown.
- **Interoperable with Steering Center.** Steering Center uses a stricter form of the same knowledge. Moving from one to the other, in both directions, must be easy.
- **Every number shows where it comes from.** Source, quote, and how sure we are. This does not change.
- **The agent proposes, the person decides.** This does not change either.

## Open questions

- Which part of the ontology is published with the framework and which part stays with ToruAI.
- How the model is stored. A graph store with a Markdown form (Relate) is being evaluated on the branch `feat/relatedb`; nothing is decided.
- Whether a problem should also record who is waiting for it and when it counts as solved, so that it is clear when a prototype has closed it.
- Problems and the description of the company live in one model for now.
