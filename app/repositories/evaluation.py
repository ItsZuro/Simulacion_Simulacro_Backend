from datetime import date

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models.account import AccountAIUsage
from app.models.evaluation import AIEvaluation, AIUsageDaily
from app.models.simulation_event import SimulationEvent


class EvaluationRepository:
    def __init__(self, db):
        self.db = db

    def get(self, session_id):
        return self.db.scalar(select(AIEvaluation).where(AIEvaluation.session_id == session_id))

    def event_counts(self, session_id):
        query = (
            select(SimulationEvent.event_type, func.count())
            .where(SimulationEvent.session_id == session_id)
            .group_by(SimulationEvent.event_type)
        )
        return dict(self.db.execute(query).all())

    def event_sample(self, session_id):
        query = select(SimulationEvent).where(SimulationEvent.session_id == session_id)
        first = list(self.db.scalars(query.order_by(SimulationEvent.elapsed_seconds, SimulationEvent.id).limit(75)))
        last = list(self.db.scalars(query.order_by(SimulationEvent.elapsed_seconds.desc(), SimulationEvent.id.desc()).limit(75)))
        unique = {event.id: event for event in first + last}
        return [
            {"event_type": event.event_type, "elapsed_seconds": event.elapsed_seconds}
            for event in sorted(unique.values(), key=lambda e: (e.elapsed_seconds, str(e.id)))
        ]

    def reserve_request(self, day: date, limit: int) -> bool:
        if limit <= 0:
            return False
        dialect = self.db.get_bind().dialect.name
        insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}[dialect]
        statement = insert(AIUsageDaily).values(day=day, requests=1)
        statement = statement.on_conflict_do_update(
            index_elements=[AIUsageDaily.day],
            set_={"requests": AIUsageDaily.requests + 1},
            where=AIUsageDaily.requests < limit,
        ).returning(AIUsageDaily.requests)
        return self.db.scalar(statement) is not None


    def reserve_account_request(self, account_id, day: date, limit: int) -> bool:
        if limit <= 0:
            return False
        insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}[self.db.get_bind().dialect.name]
        statement = insert(AccountAIUsage).values(account_id=account_id, day=day, requests=1)
        statement = statement.on_conflict_do_update(
            index_elements=[AccountAIUsage.account_id, AccountAIUsage.day],
            set_={"requests": AccountAIUsage.requests + 1},
            where=AccountAIUsage.requests < limit,
        ).returning(AccountAIUsage.requests)
        return self.db.scalar(statement) is not None
