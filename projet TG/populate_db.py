from neo4j import GraphDatabase
from faker import Faker
import random

# --- CONFIGURATION ---
URI = "bolt://localhost:7687"
AUTH = ("neo4j", "12345678")  # Mot de passe dyalk

driver = GraphDatabase.driver(URI, auth=AUTH)
fake = Faker()

def clear_database(tx):
    tx.run("MATCH (n) DETACH DELETE n")

def create_schema(tx):
    try:
        tx.run("CREATE CONSTRAINT FOR (s:Student) REQUIRE s.id IS UNIQUE")
    except: pass
    try:
        tx.run("CREATE CONSTRAINT FOR (c:Course) REQUIRE c.id IS UNIQUE")
    except: pass
    try:
        tx.run("CREATE CONSTRAINT FOR (k:Skill) REQUIRE k.id IS UNIQUE")
    except: pass

def create_data(tx):
    print("Creation des Competences (Skills)...")
    skills = ["Python", "Java", "Web Dev", "SQL", "Graph Theory", "Machine Learning", "Deep Learning", "Statistics", "DevOps"]
    for skill in skills:
        tx.run("MERGE (:Skill {id: $name, name: $name})", name=skill)

    print("Creation des Cours (Courses)...")
    courses = [
        {"id": "CS101", "name": "Intro to Programming", "level": "L1", "provides": ["Python"]},
        {"id": "CS102", "name": "Databases I", "level": "L1", "provides": ["SQL"]},
        {"id": "CS201", "name": "Object Oriented Prog", "level": "L2", "provides": ["Java"]},
        {"id": "CS202", "name": "Web Technologies", "level": "L2", "provides": ["Web Dev"]},
        {"id": "CS301", "name": "Data Analysis", "level": "L3", "provides": ["Statistics"]},
        {"id": "CS302", "name": "Graph Theory", "level": "L3", "provides": ["Graph Theory"]},
        {"id": "M101", "name": "Advanced ML", "level": "M1", "provides": ["Machine Learning"]},
        {"id": "M102", "name": "Big Data", "level": "M1", "provides": ["Deep Learning", "DevOps"]}
    ]
    
    for c in courses:
        tx.run("MERGE (:Course {id: $id, name: $name, level: $level})", id=c["id"], name=c["name"], level=c["level"])
        for skill in c["provides"]:
            # Hada howa l-bloc li kan fih l-mochkil, hna rah mslou7:
            tx.run("""
                MATCH (c:Course {id: $cid}), (s:Skill {id: $sid})
                MERGE (c)-[:PROVIDES]->(s)
            """, cid=c["id"], sid=skill)

    print("Creation des Prérequis (REQUIRES)...")
    prerequisites = [
        ("CS201", "CS101"), ("CS202", "CS102"), 
        ("CS301", "CS102"), ("M101", "CS301"), ("M102", "CS201")
    ]
    for c1, c2 in prerequisites:
        tx.run("""
            MATCH (a:Course {id: $c1}), (b:Course {id: $c2})
            MERGE (a)-[:REQUIRES]->(b)
        """, c1=c1, c2=c2)

    print("Creation des Etudiants et Notes...")
    for i in range(50):
        s_id = f"S{i:03d}"
        s_name = fake.name()
        current_level = random.choice(["L1", "L2", "L3", "M1"])
        
        tx.run("CREATE (:Student {id: $id, name: $name, current_level: $level})", id=s_id, name=s_name, level=current_level)
        
        for c in courses:
            if c["level"] < current_level: 
                grade = random.randint(10, 20)
                tx.run("""
                    MATCH (s:Student {id: $sid}), (c:Course {id: $cid})
                    MERGE (s)-[:VALIDATED {grade: $grade}]->(c)
                """, sid=s_id, cid=c["id"], grade=grade)
            elif c["level"] == current_level and random.random() > 0.5:
                grade = random.randint(5, 18)
                tx.run("""
                    MATCH (s:Student {id: $sid}), (c:Course {id: $cid})
                    MERGE (s)-[:VALIDATED {grade: $grade}]->(c)
                """, sid=s_id, cid=c["id"], grade=grade)

# --- EXECUTION ---
with driver.session() as session:
    session.execute_write(clear_database) 
    session.execute_write(create_schema)
    session.execute_write(create_data)

driver.close()
print("Terminé ! La base Neo4j est remplie.")