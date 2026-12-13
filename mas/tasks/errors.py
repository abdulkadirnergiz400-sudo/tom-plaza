class CycleError(ValueError):
    def __init__(self, path):
        self.path = tuple(path)
        super().__init__(" -> ".join(path))


class UnknownDependencyError(KeyError):
    pass


class InvalidTransition(ValueError):
    pass
