import unittest


class PackageTest(unittest.TestCase):
    def test_imports(self):
        import gvwatch

        self.assertEqual(gvwatch.__name__, "gvwatch")


if __name__ == "__main__":
    unittest.main()
