# Test plan

| Checked | Against |
|---|---|
| Heat through the board, with and without vias everywhere | A hand-calculated chain of resistances |
| Spreading along the board | The exact cooling-fin formula |
| Heat in and out, left-right and diagonal symmetry | Each other |
| Cell size | The same board with half the cell width |
| Quick search step | The full solution for every possible next via |
| Search result | Every pattern of up to three vias on a small board, and even grids |
| Bad input, command line, written files | Direct calls |
