"""Regression tests for the annotated technical limits in the contextual audit."""

import unittest

from requirements import case_checks, compare


class TechnicalRequirementsTest(unittest.TestCase):
    def test_decimal_separator_does_not_change_constraint(self):
        for source, target in (
            ('Clearance of at least 0.8 mm.', 'Odstęp co najmniej 0,8 mm.'),
            ('The deviation is ±0.05 mm.', 'Odchyłka wynosi ±0,05 mm.'),
            ('Der Spalt muss zwischen 2 und 4 mm liegen.', 'Szczelina od 2 do 4 mm.'),
            ('The dry film thickness is 80–120 µm.', 'Grubość suchej powłoki od 80 do 120 μm.'),
            ('85 % nicht überschreiten.', 'Nie przekraczać 85 %.'),
            ('The minimum dry film thickness per coat is 80 µm.', 'Minimalna grubość suchej powłoki wynosi 80 µm.'),
        ):
            with self.subTest(source=source):
                result = compare(source, target)
                self.assertEqual(result['technical_constraints'], 1)
                self.assertEqual(result['technical_constraints_kept'], 1)
                self.assertEqual(result['technical_constraints_added'], 0)

    def test_opposite_limit_and_mutated_unit_are_regressions(self):
        for target in ('Prześwit ≥ 0,8 mm.', 'Prześwit ≤ 0,8 cm.'):
            with self.subTest(target=target):
                result = compare('Clearance ≤ 0.8 mm.', target)
                self.assertEqual(result['technical_constraints_kept'], 0)
                self.assertEqual(result['technical_constraints_added'], 1)

    def test_context_regression_checks_wrong_term_separately(self):
        case = {'text': 'The opening in the pipe wall is visible.',
                'expected': ['otwór w ściance rury'], 'forbidden': ['prześwit prasy']}
        result = case_checks(case, 'Prześwit prasy jest widoczny.')
        self.assertFalse(result['expected_found'])
        self.assertTrue(result['forbidden_found'])
        self.assertTrue(result['constraints_pass'])


if __name__ == '__main__':
    unittest.main()
