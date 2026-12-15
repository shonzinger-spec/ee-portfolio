# Test plan

- Check plated annular via conductance against the `k A / L` equation.
- Verify temperatures are finite, above ambient near the source, and heat leaving the boundary balances injected power.
- Confirm candidate locations, count, and spacing constraints.
- Verify greedy via placement lowers the junction proxy, records non-increasing steps, and preserves energy balance.
- Run the negative gate that removes via barrel links from an isolated copy and confirm the expected optimization test fails.
- Run CLI outputs and inspect JSON, CSV, and SVG artifacts.
