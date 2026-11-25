"""Party invites: one waiting at a time, a minute to answer, shown on the Party page (which refreshes by itself)."""

import time

import pytest

from cococap.errors import CustomError
from cococap.services import party_invites as invites
from cococap.services.party import Party

T = 1_000_000.0


async def test_an_invite_waits_a_minute_and_then_is_gone(db):
    party = await Party.create(1)
    invite = invites.offer(party, 1, 2, now=T)
    assert invite.expires_at == T + invites.INVITE_SECONDS == T + 60
    assert invites.pending_for(2, now=T + 59) == invite
    assert invites.pending_for(2, now=T + 60) is None  # expired exactly at the minute
    with pytest.raises(CustomError, match="expired"):
        await invites.accept(2, now=T + 61)


async def test_only_one_invite_can_wait_for_a_player_at_a_time(db):
    first = await Party.create(1)
    second = await Party.create(3)
    invites.offer(first, 1, 2, now=T)
    with pytest.raises(CustomError, match="already has an invite"):
        invites.offer(second, 3, 2, now=T + 10)
    invites.offer(second, 3, 2, now=T + 61)  # once the first has expired, a new one is fine
    assert invites.pending_for(2, now=T + 62).party_id == second.party_id
    invites.offer(first, 1, 4, now=T + 62)  # and a different player can be invited meanwhile


async def test_accepting_joins_the_party_and_uses_the_invite_up(db):
    party = await Party.create(1)
    invites.offer(party, 1, 2, now=T)
    joined = await invites.accept(2, now=T + 5)
    assert joined.party_id == party.party_id and (await Party.for_user(2)).party_id == party.party_id
    assert invites.pending_for(2, now=T + 6) is None


async def test_a_failed_join_still_uses_the_invite_up_and_a_gone_party_says_so(db):
    party = await Party.create(1)
    invites.offer(party, 1, 2, now=T)
    await Party.create(2)  # they made their own party meanwhile
    with pytest.raises(CustomError, match="already in a party"):
        await invites.accept(2, now=T + 1)
    assert invites.pending_for(2, now=T + 2) is None
    invites.offer(party, 1, 3, now=T)
    await party.delete()
    with pytest.raises(CustomError, match="disbanded"):
        await invites.accept(3, now=T + 1)


async def test_declining_drops_the_invite(db):
    party = await Party.create(1)
    invites.offer(party, 1, 2, now=T)
    assert invites.decline(2, now=T + 1) is True and invites.pending_for(2, now=T + 2) is None
    assert invites.decline(2, now=T + 3) is False


# ---- the Party page ----------------------------------------------------------------------------------------------


