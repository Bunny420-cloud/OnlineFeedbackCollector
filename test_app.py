import unittest
import pytest
import os

if __name__ == "__main__":
    test_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend", "tests")
    raise SystemExit(pytest.main(["-v", test_path]))
