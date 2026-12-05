from aap.mask import Masker

# Fake identifiers assembled from pieces so this file holds no real-looking secret.
ACCOUNT = "1234" + "5678" + "9012"
ACCESS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
TEMP_KEY = "ASIA" + "ABCDEFGHIJKLMNOP"
PUBLIC_KEY = "pk-lf-" + "11111111-2222-3333-4444-555555555555"
SECRET_KEY = "sk-lf-" + "11111111-2222-3333-4444-555555555555"
PROJECT = "cm" + "abcdefghij0123456789"


def test_arn_account_masked():
    m = Masker()
    text = f"arn:aws:iam::{ACCOUNT}:user/aap-bedrock"
    assert m.mask(text) == "arn:aws:iam::<account>:user/aap-bedrock"
    assert m.leaks(text) == [ACCOUNT]


def test_account_next_to_the_word_masked_but_plain_numbers_stay():
    m = Masker()
    assert m.mask(f"Account: {ACCOUNT}") == "Account: <account>"
    assert m.mask('"AccountId": "' + ACCOUNT + '"') == '"AccountId": "<account>"'
    assert m.mask("bytes 123456789012") == "bytes 123456789012"


def test_access_keys_masked():
    m = Masker()
    assert m.mask(f"{ACCESS_KEY} and {TEMP_KEY}") == "<aws-key> and <aws-key>"


def test_langfuse_keys_and_project_masked():
    m = Masker()
    out = m.mask(f"{PUBLIC_KEY} {SECRET_KEY} https://cloud.langfuse.com/project/{PROJECT}/traces")
    assert "lf-" not in out and PROJECT not in out
    assert "/project/<project>/traces" in out


def test_home_path_masked():
    assert Masker().mask("/Users/somebody/projects/x") == "/Users/<user>/projects/x"


def test_email_outside_example_domains_masked():
    m = Masker()
    assert m.mask("a@example.com b@example.org c@someone.io") == "a@example.com b@example.org <email>"
    assert m.mask("x@example.co.uk") == "x@example.co.uk"


def test_registered_value_masked_and_listed_as_leak():
    m = Masker({"secret-project-name": "<project>"})
    assert m.mask("see secret-project-name") == "see <project>"
    assert m.leaks("see secret-project-name") == ["secret-project-name"]
    assert m.leaks("see <project>") == []


def test_mask_obj_walks_keys_and_nested_values():
    out = Masker().mask_obj({"/Users/abcd/k": ["/Users/abcd/v", 3, {"e": "q@corp.io"}]})
    assert out == {"/Users/<user>/k": ["/Users/<user>/v", 3, {"e": "<email>"}]}


def test_masked_text_has_no_leaks():
    m = Masker()
    text = f"arn:aws:iam::{ACCOUNT}:root {ACCESS_KEY} {PUBLIC_KEY} /Users/abcd/x q@corp.io"
    assert m.leaks(m.mask(text)) == []
