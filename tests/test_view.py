import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import view


class ViewerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'input.txt'

    def test_legacy_unquoted_layers_and_custom_inner_plot_name(self):
        self.source.write_text('(layers (0 F.Cu signal) (1 "In1.Cu" power "Ground") '
                               '(31 B.Cu signal) (44 Edge.Cuts user) (49 F.Fab user))')
        self.assertEqual(view.layers(self.source), {
            'F.Cu': 'F_Cu', 'In1.Cu': 'Ground', 'B.Cu': 'B_Cu', 'Edge.Cuts': 'Edge_Cuts'})

    def test_bounds_preserve_page_offset_and_margin(self):
        edge = '<path d="M-2.5 120.0 L20.5 120.0 L20.5 150.0 L-2.5 150.0 Z"/>'
        self.assertEqual(view.bounds(edge), (-3.5, 119, 25, 32))

    def test_crop_rejects_invalid_extents(self):
        for value in ('0,1,2', '0,0,0,1', '0,0,1,-1', 'nan,1,2,3', '1,2,inf,4'):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                view.area(value)

    def test_worklist_maps_endpoints_not_spans_or_headings(self):
        self.source.write_text('## Summary (3)\n| # | From | To | Span |\n'
                               '| 1 | A @ -0.25, 30.5 | B @ 12.0,9 | 42 |\n')
        svg, count = view.overlay(self.source, 10)
        self.assertEqual(count, 1)
        self.assertIn('M-0.25 30.5L12.0 9', svg)
        self.assertIn('cx="-0.25" cy="30.5"', svg)
        self.assertIn('cx="12.0" cy="9"', svg)
