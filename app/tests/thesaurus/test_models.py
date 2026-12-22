from thesaurus.models import Concept, Thesaurus


def test_natural_keys(db):
    thesaurus = Thesaurus.objects.create(sgid="tsr_thesaurus")
    concept = Concept.objects.create(sgid="cpt_thesaurus-concept", thesaurus=thesaurus)

    assert Thesaurus.objects.get_by_natural_key("tsr_thesaurus") == thesaurus
    assert Concept.objects.get_by_natural_key("tsr_thesaurus", "cpt_thesaurus-concept") == concept
