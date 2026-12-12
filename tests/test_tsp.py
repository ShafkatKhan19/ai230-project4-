import pytest

from conftest import random_matrix
from routeplanner import tsp


@pytest.mark.parametrize("k", [1, 2, 3])
def test_tiny_instances(k):
    D = random_matrix(k, 0)
    tour, cost = tsp.held_karp(D)
    assert tsp.is_valid_tour(tour, k)
    assert cost == pytest.approx(tsp.brute_force(D)[1])


@pytest.mark.parametrize("seed", range(15))
@pytest.mark.parametrize("symmetric", [True, False])
def test_held_karp_matches_brute_force(seed, symmetric):
    k = 4 + seed % 5                       # 4..8 stops
    D = random_matrix(k, seed, symmetric)
    hk_tour, hk_cost = tsp.held_karp(D)
    _, bf_cost = tsp.brute_force(D)
    assert tsp.is_valid_tour(hk_tour, k)
    assert hk_cost == pytest.approx(bf_cost)
    assert tsp.tour_cost(hk_tour, D) == pytest.approx(hk_cost)   # reported cost is real


def test_tour_cost_includes_return_leg():
    D = [[0, 1, 9], [9, 0, 2], [3, 9, 0]]
    assert tsp.tour_cost([0, 1, 2], D) == 1 + 2 + 3


@pytest.mark.parametrize("seed", range(10))
def test_heuristics_return_valid_tours(seed):
    k = 12
    D = random_matrix(k, seed)
    nn = tsp.nearest_neighbor(D)
    for tour in (nn, tsp.two_opt(nn, D), tsp.or_opt(nn, D), tsp.local_search(nn, D),
                 tsp.simulated_annealing(nn, D, iterations=2000, seed=seed)):
        assert tsp.is_valid_tour(tour, k)


@pytest.mark.parametrize("seed", range(10))
def test_local_search_never_makes_tour_worse(seed):
    D = random_matrix(15, seed)
    nn = tsp.nearest_neighbor(D)
    base = tsp.tour_cost(nn, D)
    assert tsp.tour_cost(tsp.two_opt(nn, D), D) <= base + 1e-9
    assert tsp.tour_cost(tsp.or_opt(nn, D), D) <= base + 1e-9
    assert tsp.tour_cost(tsp.simulated_annealing(nn, D, iterations=3000, seed=1), D) <= base + 1e-9


def test_reversal_delta_matches_full_recompute():
    D = random_matrix(10, 7)          # asymmetric on purpose
    tour = tsp.nearest_neighbor(D)
    fwd, bwd = tsp._prefix_costs(tour, D)
    base = tsp.tour_cost(tour, D)
    for i in range(1, 9):
        for j in range(i + 1, 10):
            new = tour[:i] + tour[i:j + 1][::-1] + tour[j + 1:]
            assert tsp.reversal_delta(tour, D, i, j, fwd, bwd) == pytest.approx(tsp.tour_cost(new, D) - base)


def test_relocation_delta_matches_full_recompute():
    D = random_matrix(9, 8)
    tour = tsp.nearest_neighbor(D)
    base = tsp.tour_cost(tour, D)
    for i in range(1, 9):
        for j in range(i, min(i + 3, 9)):
            for p in range(9):
                if i - 1 <= p <= j:
                    continue
                new = tsp._relocate(tour, i, j, p)
                assert tsp.is_valid_tour(new, 9)
                assert tsp.relocation_delta(tour, D, i, j, p) == pytest.approx(tsp.tour_cost(new, D) - base)


def test_two_opt_result_is_a_local_optimum():
    D = random_matrix(12, 3, symmetric=True)
    tour = tsp.two_opt(tsp.nearest_neighbor(D), D)
    fwd, bwd = tsp._prefix_costs(tour, D)
    for i in range(1, 11):
        for j in range(i + 1, 12):
            assert tsp.reversal_delta(tour, D, i, j, fwd, bwd) >= -1e-9


def test_annealing_is_reproducible():
    D = random_matrix(14, 4)
    a = tsp.simulated_annealing(tsp.nearest_neighbor(D), D, iterations=5000, seed=9)
    b = tsp.simulated_annealing(tsp.nearest_neighbor(D), D, iterations=5000, seed=9)
    assert a == b


def test_nearest_neighbor_can_be_far_from_optimal():
    """A known bad case for greedy: stops on a line, depot in the middle.
    Greedy zig-zags back and forth across the depot."""
    xs = [0, 1, -2, 4, -8, 16]          # depot at 0, each stop a bit further on the other side
    D = [[abs(a - b) for b in xs] for a in xs]
    nn_cost = tsp.tour_cost(tsp.nearest_neighbor(D), D)
    _, opt = tsp.held_karp(D)
    assert opt == 48                     # go to 16, back past 0 to -8: 2 * (16 + 8)
    assert nn_cost > 1.2 * opt
    # local search repairs this particular case
    assert tsp.tour_cost(tsp.local_search(tsp.nearest_neighbor(D), D), D) == pytest.approx(opt)
