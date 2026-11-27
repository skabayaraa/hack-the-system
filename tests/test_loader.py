import json
import os
import tempfile
import unittest

from tests.helpers import ROOT  # noqa: F401  (sys.path тохируулна)
import loader


def write(d, name, text, enc="utf-8"):
    if enc == "cp1251":  # хуучин монгол фонтын орлуулга
        text = text.translate(str.maketrans({"Ө": "Є", "ө": "є", "Ү": "Ї", "ү": "ї"}))
    with open(os.path.join(d, name), "w", encoding=enc, newline="") as f:
        f.write(text)


class LoaderTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_mongolian_headers_semicolon_cp1251(self):
        write(self.d, "хүн_persons.csv",
              "Бичлэгийн дугаар;Нэр;Эцгийн нэр;Ургийн овог;Регистр;Бүтэн нэр\n"
              "p1;Дорж;Алтан;Боржигон;УБ90010112;Алтан Дорж\n", enc="cp1251")
        write(self.d, "entities.csv", "id,Байгууллагын нэр,Хаяг,Үүсгэн байгуулагдсан огноо\ne1,SYN ХХК,Хан-Уул,01.04.2014\n")
        write(self.d, "ownership.csv", "subject,owner,role,share,date,status\ne1,p1,founder,\"70,5%\",2014/04/01,active\n")
        write(self.d, "activities.csv", "recordId,code,name\ne1,B07.29,Хүдэр\n")
        write(self.d, "positions.csv", "organization,positionName,directCodes,nominationDate\nЯам,Дарга,B07,2026-10-15\n")
        t, rep = loader.load_raw(self.d)
        self.assertEqual(rep["errors"], [])
        p = t["persons"][0]
        self.assertEqual(p["givenName"], "Дорж")
        self.assertEqual(p["patronymicName"], "Алтан")
        self.assertEqual(p["identifierMasked"], "уб****0112", "бүтэн регистрийг заавал далдлах ёстой")
        self.assertNotIn("fullName", p, "бүтэн нэр хадгалагдах ёсгүй")
        self.assertTrue(p["pseudonymId"].startswith("PSN-"))
        self.assertEqual(t["entities"][0]["foundingDate"], "2014-04-01")
        r = t["relationships"][0]
        self.assertEqual((r["roleName"], r["sharePercent"], r["statementDate"], r["status"]),
                         ("Үүсгэн байгуулагч", "70.5", "2014-04-01", "Идэвхтэй"))
        self.assertTrue(any("kinship" in w for w in rep["warnings"]))

    def test_missing_required_column_is_error(self):
        write(self.d, "persons.csv", "foo,bar\n1,2\n")
        _, rep = loader.load_raw(self.d)
        self.assertTrue(any("заавал байх багана" in e for e in rep["errors"]))

    def test_bods_json(self):
        stmts = [
            {"statementId": "s1", "recordId": "p1", "recordType": "person", "statementDate": "2025-01-01",
             "recordDetails": {"names": [{"type": "legal", "fullName": "A B", "givenName": "Бат", "patronymicName": "Дорж"}],
                               "identifiers": [{"id": "жш****1234"}]}},
            {"statementId": "s2", "recordId": "e1", "recordType": "entity", "statementDate": "2025-01-01",
             "recordDetails": {"name": "SYN ХХК", "foundingDate": "2020-01-01", "addresses": [{"type": "registered", "address": "УБ"}]}},
            {"statementId": "s3", "recordId": "r1", "recordType": "relationship", "statementDate": "2025-01-01",
             "recordDetails": {"subject": "e1", "interestedParty": "p1",
                               "interests": [{"type": "shareholding", "share": {"exact": 40}, "startDate": "2020-01-01",
                                              "endDate": "2024-06-01"}]}},
        ]
        write(self.d, "bods.json", json.dumps(stmts, ensure_ascii=False))
        t, rep = loader.load_raw(self.d)
        self.assertEqual(len(t["persons"]), 1)
        self.assertEqual(t["persons"][0]["identifierMasked"], "жш****1234")
        rels = sorted(t["relationships"], key=lambda r: r["statementDate"])
        self.assertEqual([r["recordStatus"] for r in rels], ["new", "closed"])
        self.assertEqual(rels[0]["roleName"], "Хувьцаа эзэмшигч")
        self.assertEqual(rels[1]["statementDate"], "2024-06-01")

    def test_dangling_reference_warning(self):
        write(self.d, "persons.csv", "recordId,givenName\np1,Бат\n")
        write(self.d, "entities.csv", "recordId,name\ne1,X\n")
        write(self.d, "relationships.csv", "subject,interestedParty,statementDate\ne1,p404,2020-01-01\n")
        _, rep = loader.load_raw(self.d)
        self.assertTrue(any("олдсонгүй" in w and "relationships" in w for w in rep["warnings"]))

    def test_candidates_and_position_mapping(self):
        cands = loader.read_candidates(os.path.join(ROOT, "data", "candidates.csv"))
        self.assertEqual(len(cands), 6)
        pos = [{"positionId": "X", "organization": cands[0]["organization"], "positionName": cands[0]["positionName"]}]
        self.assertEqual(loader.position_for(cands[0], pos)["positionId"], "X")
        self.assertIsNone(loader.position_for(cands[5], pos))


if __name__ == "__main__":
    unittest.main()
