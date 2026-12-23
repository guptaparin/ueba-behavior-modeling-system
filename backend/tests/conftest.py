import pytest

from app.generator import generate_dataset


@pytest.fixture(scope="session")
def dataset():
    return generate_dataset(seed=11, n_users=12)


@pytest.fixture(scope="session")
def bundle(dataset):
    from app.model import train

    return train(dataset, seed=0)
