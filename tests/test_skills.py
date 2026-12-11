import unittest

from services.skill_extractor import extract_skills


class TestSkillExtractor(unittest.TestCase):
    def test_extract_known_skills(self):
        text = (
            "Technical Skills: Python, FastAPI, REST APIs, MySQL, ChromaDB, "
            "Sentence Transformers, Scikit-Learn, C++, GitHub."
        )
        skills = extract_skills(text)

        self.assertIn("python", skills)
        self.assertIn("fastapi", skills)
        self.assertIn("rest api", skills)
        self.assertIn("mysql", skills)
        self.assertIn("chromadb", skills)
        self.assertIn("sentence transformers", skills)
        self.assertIn("scikit-learn", skills)
        self.assertIn("c++", skills)
        self.assertIn("github", skills)

    def test_no_partial_word_false_positive(self):
        text = "Frontend work using JavaScript and HTML only."
        skills = extract_skills(text)

        self.assertIn("javascript", skills)
        self.assertIn("html", skills)
        self.assertNotIn("java", skills)


if __name__ == "__main__":
    unittest.main()
