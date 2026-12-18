#include <unity.h>

#include <string>

#include "Crypto.h"

using namespace likolens;

namespace {

std::string hexDigest(const Digest& digest) {
    return toHex(digest.data(), digest.size());
}

}

void setUp() {}

void tearDown() {}

void test_sha256_reference_vectors() {
    TEST_ASSERT_EQUAL_STRING("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                             hexDigest(sha256("")).c_str());
    TEST_ASSERT_EQUAL_STRING("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                             hexDigest(sha256("abc")).c_str());
    TEST_ASSERT_EQUAL_STRING("248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
                             hexDigest(sha256("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq")).c_str());
}

void test_sha256_streaming_matches_single_call() {
    Sha256 hash;
    hash.update("abcdbcdecdefdefgefghfghighijhijk");
    hash.update("ijkljklmklmnlmnomnopnopq");
    TEST_ASSERT_EQUAL_STRING(hexDigest(sha256("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq")).c_str(),
                             hexDigest(hash.finish()).c_str());
}

void test_hmac_rfc4231_case_2() {
    const std::string key = "Jefe";
    const Digest digest = hmacSha256(reinterpret_cast<const std::uint8_t*>(key.data()), key.size(),
                                     "what do ya want for nothing?");
    TEST_ASSERT_EQUAL_STRING("5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
                             hexDigest(digest).c_str());
}

void test_hmac_with_long_key() {
    const std::string key(131, static_cast<char>(0xaa));
    const Digest digest = hmacSha256(reinterpret_cast<const std::uint8_t*>(key.data()), key.size(),
                                     "Test Using Larger Than Block-Size Key - Hash Key First");
    TEST_ASSERT_EQUAL_STRING("60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54",
                             hexDigest(digest).c_str());
}

void test_signer_matches_server_algorithm() {
    const MessageSigner signer("device-token");
    TEST_ASSERT_EQUAL_STRING("b0e0e1fcf5ca15f6d802604ea42a797902335a8c558e1c5adcf5c43c4238b22f",
                             signer.sign("likolens/v1/devices/LL-1/config", "{\"a\":1}").c_str());
}

void test_signer_rejects_tampering() {
    const MessageSigner signer("device-token");
    const std::string signature = signer.sign("topic", "body");
    TEST_ASSERT_TRUE(signer.verify("topic", "body", signature));
    TEST_ASSERT_FALSE(signer.verify("topic", "body!", signature));
    TEST_ASSERT_FALSE(signer.verify("other", "body", signature));
    TEST_ASSERT_FALSE(MessageSigner("other-token").verify("topic", "body", signature));
}

void test_constant_time_compare() {
    TEST_ASSERT_TRUE(equalsConstantTime("abc", "abc"));
    TEST_ASSERT_FALSE(equalsConstantTime("abc", "abd"));
    TEST_ASSERT_FALSE(equalsConstantTime("abc", "ab"));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_sha256_reference_vectors);
    RUN_TEST(test_sha256_streaming_matches_single_call);
    RUN_TEST(test_hmac_rfc4231_case_2);
    RUN_TEST(test_hmac_with_long_key);
    RUN_TEST(test_signer_matches_server_algorithm);
    RUN_TEST(test_signer_rejects_tampering);
    RUN_TEST(test_constant_time_compare);
    return UNITY_END();
}
