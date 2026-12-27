def effective_actions(parent, profile, task, current, permitted):
    scopes = [parent, task, getattr(profile, 'action_ceiling', None), current, permitted]
    valid = True
    for i, scope in enumerate(scopes):
        if type(scope) is not tuple:
            valid = False
            break
        for action in scope:
            if type(action) is not str or not action or action != action.strip():
                valid = False
                break
    if not valid:
        return frozenset()
    return frozenset.intersection(*[frozenset(scope) for scope in scopes])
