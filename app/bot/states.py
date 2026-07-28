from aiogram.fsm.state import State, StatesGroup


class CandidateEdit(StatesGroup):
    waiting_for_answer = State()


class KnowledgeEdit(StatesGroup):
    waiting_for_answer = State()
