"""A synthetic BSc Computer Science study plan (133 credit hours, 8 levels).

The structure mirrors a typical Saudi CS programme (university, college, core and
elective requirements on a 5-point GPA system). Course codes and titles are
illustrative; they are not any university's official catalogue.
"""
from __future__ import annotations

# code, title, credits, level, category, prerequisites, offered ("both" | "1" | "2"), difficulty, description
# difficulty shifts the simulated score of the synthetic cohort (negative = harder).
COURSES = [
    # Level 1
    ("ENG 101", "English Language I", 3, 1, "University Requirement", [], "both", 2, "Academic reading, writing and listening skills."),
    ("ARAB 101", "Arabic Language Skills", 2, 1, "University Requirement", [], "both", 5, "Arabic grammar and expression for academic use."),
    ("ISLM 101", "Islamic Culture I", 2, 1, "University Requirement", [], "both", 6, "Foundations of Islamic culture."),
    ("MATH 101", "Calculus I", 4, 1, "College Requirement", [], "both", -3, "Limits, derivatives and integrals of one variable."),
    ("CS 101", "Introduction to Computing", 3, 1, "Major Core", [], "both", 4, "Computing concepts, problem solving and ethics."),
    ("CS 111", "Programming I", 4, 1, "Major Core", [], "both", -1, "Structured programming in Python."),
    # Level 2
    ("ENG 102", "English Language II", 3, 2, "University Requirement", ["ENG 101"], "both", 2, "Technical and scientific English."),
    ("MATH 102", "Calculus II", 4, 2, "College Requirement", ["MATH 101"], "both", -6, "Integration techniques, series and multivariable basics."),
    ("MATH 151", "Discrete Mathematics", 3, 2, "College Requirement", ["MATH 101"], "both", -3, "Logic, sets, relations, graphs and counting."),
    ("PHYS 101", "General Physics I", 4, 2, "College Requirement", [], "both", -4, "Mechanics, energy and motion."),
    ("CS 112", "Programming II", 4, 2, "Major Core", ["CS 111"], "both", -2, "Object-oriented programming, recursion and files."),
    # Level 3
    ("ISLM 102", "Islamic Culture II", 2, 3, "University Requirement", ["ISLM 101"], "both", 6, "Islamic values and society."),
    ("MATH 201", "Linear Algebra", 3, 3, "College Requirement", ["MATH 102"], "both", -4, "Vectors, matrices, eigenvalues."),
    ("STAT 201", "Probability and Statistics", 3, 3, "College Requirement", ["MATH 102"], "both", -3, "Probability, distributions and inference."),
    ("CS 211", "Data Structures", 3, 3, "Major Core", ["CS 112", "MATH 151"], "both", -8, "Lists, stacks, queues, trees, hashing and graphs."),
    ("CS 221", "Computer Organization", 3, 3, "Major Core", ["CS 112"], "both", -3, "Digital logic, CPU architecture and assembly."),
    ("CS 231", "Object-Oriented Design", 3, 3, "Major Core", ["CS 112"], "both", 0, "Design patterns, UML and clean code."),
    # Level 4
    ("ARAB 102", "Arabic Writing", 2, 4, "University Requirement", ["ARAB 101"], "both", 5, "Academic and professional writing in Arabic."),
    ("CS 212", "Design and Analysis of Algorithms", 3, 4, "Major Core", ["CS 211"], "both", -7, "Complexity, divide and conquer, dynamic programming, graphs."),
    ("CS 241", "Database Systems", 3, 4, "Major Core", ["CS 211"], "both", -1, "Relational model, SQL, normalization and transactions."),
    ("CS 251", "Operating Systems", 3, 4, "Major Core", ["CS 211", "CS 221"], "both", -4, "Processes, scheduling, memory and file systems."),
    ("CS 261", "Software Engineering I", 3, 4, "Major Core", ["CS 231"], "both", 2, "Requirements, design, testing and agile processes."),
    ("CS 271", "Theory of Computation", 3, 4, "Major Core", ["CS 211"], "both", -6, "Automata, grammars, computability."),
    # Level 5
    ("ISLM 103", "Islamic Culture III", 2, 5, "University Requirement", ["ISLM 102"], "both", 6, "Economic and social systems in Islam."),
    ("CS 311", "Artificial Intelligence", 3, 5, "Major Core", ["CS 212", "STAT 201"], "both", -4, "Search, knowledge representation, reasoning and agents."),
    ("CS 321", "Computer Networks", 3, 5, "Major Core", ["CS 251"], "both", -2, "Layered models, TCP/IP, routing and sockets."),
    ("CS 331", "Web Application Development", 3, 5, "Major Core", ["CS 241"], "both", 3, "Full-stack web development with REST APIs."),
    ("CS 341", "Human-Computer Interaction", 3, 5, "Major Core", ["CS 261"], "both", 4, "User-centred design, prototyping and evaluation."),
    ("CS 362", "Software Engineering II", 3, 5, "Major Core", ["CS 261"], "both", 1, "Architecture, DevOps, quality and project management."),
    # Level 6
    ("CS 351", "Machine Learning", 3, 6, "Major Core", ["CS 311", "MATH 201"], "both", -4, "Supervised and unsupervised learning, evaluation."),
    ("CS 361", "Information Security", 3, 6, "Major Core", ["CS 321"], "both", -2, "Cryptography, access control and secure systems."),
    ("CS 371", "Compiler Construction", 3, 6, "Major Core", ["CS 212", "CS 271"], "1", -6, "Lexing, parsing, semantic analysis and code generation."),
    ("CS 381", "Parallel and Distributed Computing", 3, 6, "Major Core", ["CS 251"], "2", -3, "Concurrency, message passing and distributed systems."),
    ("CS 391", "Research Methods in Computing", 2, 6, "Major Core", ["ENG 102"], "both", 4, "Literature review, experiments and technical writing."),
    # Level 7-8
    ("ISLM 104", "Islamic Culture IV", 2, 7, "University Requirement", ["ISLM 103"], "both", 6, "Contemporary issues and Islamic ethics."),
    ("CS 411", "Cloud Computing", 3, 7, "Major Core", ["CS 321"], "both", 0, "Virtualisation, containers and cloud services."),
    ("CS 491", "Graduation Project I", 3, 7, "Major Core", ["CS 362", "CS 391"], "both", 3, "Project proposal, analysis and design (senior standing)."),
    ("CS 431", "Professional Ethics in Computing", 2, 8, "Major Core", [], "both", 5, "Law, privacy, professional responsibility."),
    ("CS 492", "Graduation Project II", 4, 8, "Major Core", ["CS 491"], "both", 4, "Implementation, evaluation and defence."),
    # Major electives (choose 4)
    ("CS 441", "Mobile Application Development", 3, 7, "Major Elective", ["CS 331"], "both", 3, "Cross-platform mobile apps."),
    ("CS 442", "Computer Vision", 3, 7, "Major Elective", ["CS 351"], "1", -3, "Image processing and deep vision models."),
    ("CS 443", "Agentic AI Systems", 3, 7, "Major Elective", ["CS 311"], "both", 0, "LLM agents, tool calling and multi-agent systems."),
    ("CS 444", "Data Mining", 3, 7, "Major Elective", ["CS 241", "STAT 201"], "both", -1, "Pattern discovery, clustering and association rules."),
    ("CS 445", "Cybersecurity Operations", 3, 7, "Major Elective", ["CS 361"], "2", -1, "Monitoring, incident response and forensics."),
    ("CS 446", "Big Data Analytics", 3, 7, "Major Elective", ["CS 241"], "both", 0, "Distributed data processing and analytics."),
    ("CS 447", "Natural Language Processing", 3, 8, "Major Elective", ["CS 311"], "2", -2, "Text processing, language models and Arabic NLP."),
    ("CS 448", "Deep Learning", 3, 8, "Major Elective", ["CS 351"], "2", -4, "Neural networks, CNNs, transformers."),
    # Free electives (choose 2)
    ("BUS 101", "Introduction to Business", 3, 6, "Free Elective", [], "both", 4, "Business functions and organisations."),
    ("ENT 201", "Entrepreneurship and Innovation", 3, 6, "Free Elective", [], "both", 4, "Opportunity discovery and venture creation."),
    ("PSY 101", "Introduction to Psychology", 3, 6, "Free Elective", [], "both", 3, "Behaviour, cognition and learning."),
]

REQUIREMENTS = {
    # category: credits required
    "University Requirement": 18,
    "College Requirement": 21,
    "Major Core": 76,
    "Major Elective": 12,
    "Free Elective": 6,
}
TOTAL_CREDITS = sum(REQUIREMENTS.values())  # 133
ELECTIVE_COUNTS = {"Major Elective": 4, "Free Elective": 2}
PROGRAM_NAME = "BSc Computer Science"
PROGRAM_SEMESTERS = 8
