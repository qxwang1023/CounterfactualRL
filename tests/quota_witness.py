"""Test the standard-library audit on signed toy populations only."""
from lab.storage import write
from tests.quota_projection import toy
from tools import check_quota_facts as facts
from tools import quota_analyze as producer
from tools import quota_evidence as evidence


def publish_toy(directory, sizes=(72, 39, 19, 0)):
    data = evidence.validate(*toy(sizes))
    result = producer.calculate(data)
    for name, doc in data.chain.seals.items():
        write(directory/evidence.seal.filename(name), doc)
    for name, f in evidence.FILES.items():
        write(directory/f, getattr(data, name))
    for name, f in producer.FILES.items():
        write(directory/f, result[name])
    s = data.schedule
    s2 = facts.Roster(s.registration, s.experiment, s.training, s.timed, s.original,
                      data.costs["body"]["metadata"]["raw_limit"], s.offset)
    return facts.read(directory, s2)
