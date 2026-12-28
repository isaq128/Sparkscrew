"""Comprehensive end-to-end tests for Sparkscrew security, encryption, cap, and workflows."""

from __future__ import annotations

import io
import sqlite3
import tempfile
from pathlib import Path

from PIL import Image
from starlette.testclient import TestClient

from app.main import cipher, create_app, rate_limiter
from app.security import FieldCipher


def _make_test_jpeg() -> bytes:
    img = Image.new("RGB", (320, 200), color=(249, 115, 22))
    buf = io.BytesIO()
    exif = img.getexif()
    exif[0x010E] = "SECRET_GPS_EXIF_MARKER"
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_field_cipher_aad_and_tamper():
    c = FieldCipher(b"\x11" * 32)
    ct = c.encrypt_text("+91 98450 12345", "user:1:phone")
    assert ct and ct.startswith("enc:v1:")
    assert "98450" not in ct
    assert c.decrypt_text(ct, "user:1:phone") == "+91 98450 12345"
    # Swapping AAD must fail authentication
    try:
        c.decrypt_text(ct, "user:2:phone")
        raise AssertionError("AAD swap should have raised ValueError")
    except ValueError:
        pass


def test_end_to_end_flows():
    rate_limiter.reset()
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test_sparkscrew.db"
        app = create_app(db_path=db_path, seed_demo=False)

        with TestClient(app) as admin_client, \
             TestClient(app) as emp_client, \
             TestClient(app) as emp2_client, \
             TestClient(app) as stu1_client, \
             TestClient(app) as stu2_client:

            # 1. Health & Security Headers
            r = admin_client.get("/api/health")
            assert r.status_code == 200
            assert r.json()["encryption"] == "AES-256-GCM"
            assert r.headers["x-content-type-options"] == "nosniff"
            assert r.headers["x-frame-options"] == "DENY"
            assert "no-store" in r.headers["cache-control"]
            assert "content-security-policy" in r.headers

            # SPA page loads
            spa = admin_client.get("/student")
            assert spa.status_code == 200
            assert "Sparkcrew" in spa.text

            # 2. Unauthenticated protections
            assert emp_client.get("/api/employer/applications").status_code == 401
            assert admin_client.get("/api/admin/overview").status_code == 401

            # 3. Admin sets launch cap to 1 to test atomic cap enforcement
            r = admin_client.post(
                "/api/auth/login",
                json={"email": "founder@sparkscrew.in", "password": "Sparkscrew@Blr2026!"},
            )
            assert r.status_code == 200
            admin_csrf = r.json()["csrf_token"]

            # Missing CSRF header must be blocked
            assert admin_client.patch("/api/admin/settings", json={"student_cap": 1}).status_code == 403
            r = admin_client.patch(
                "/api/admin/settings",
                json={"student_cap": 1},
                headers={"X-Sparkscrew-CSRF": admin_csrf},
            )
            assert r.status_code == 200

            # 4. Register Employers (not capped by student cap!)
            r = emp_client.post(
                "/api/auth/register",
                json={
                    "role": "employer",
                    "full_name": "Ramesh Shetty",
                    "business_name": "Kaveri Fresh Mart",
                    "email": "ramesh@kaveri.test",
                    "password": "StrongPassword123",
                    "phone": "9845011223",
                    "area": "Indiranagar",
                },
            )
            assert r.status_code == 201, r.text
            emp_csrf = r.json()["csrf_token"]

            r = emp2_client.post(
                "/api/auth/register",
                json={
                    "role": "employer",
                    "full_name": "Other Owner",
                    "business_name": "Other Store",
                    "email": "other@store.test",
                    "password": "StrongPassword123",
                    "area": "HSR Layout",
                },
            )
            assert r.status_code == 201

            # Employer posts a "Student Decides" evening shift (7-11 PM)
            r = emp_client.post(
                "/api/jobs",
                json={
                    "store_name": "Kaveri Fresh Mart",
                    "title": "Evening Billing Helper",
                    "area": "Indiranagar",
                    "job_type": "part_time",
                    "shift_start": "19:00",
                    "shift_end": "23:00",
                    "shift_days": "Mon–Sat",
                    "pay_type": "student_decides",
                    "slots": 2,
                    "requirements": "Comfortable with UPI billing",
                    "skills": ["Billing & POS", "Kannada"],
                },
                headers={"X-Sparkscrew-CSRF": emp_csrf},
            )
            assert r.status_code == 201, r.text
            job_id = r.json()["job"]["id"]

            # Public jobs listing MUST be locked behind login (401)
            assert stu1_client.get("/api/jobs").status_code == 401
            pub_stats = stu1_client.get("/api/stats").json()
            assert pub_stats["open_jobs_count"] is None
            assert pub_stats["waitlist_open"] is False

            # Waitlist MUST be locked (403) while student spots remain open!
            wl_early = stu2_client.post(
                "/api/waitlist",
                json={
                    "full_name": "Too Early",
                    "email": "early@stu.test",
                    "area": "Koramangala",
                    "fee_acknowledged": True,
                },
            )
            assert wl_early.status_code == 403 and wl_early.json()["code"] == "WAITLIST_CLOSED"

            # Logged-in employer/student can view jobs, without leaking employer phone
            pub_jobs = emp_client.get("/api/jobs").json()["jobs"]
            assert len(pub_jobs) == 1
            assert "98450" not in str(pub_jobs[0])

            # 5. Register Student #1 (fills cap 1/1)
            r = stu1_client.post(
                "/api/auth/register",
                json={
                    "role": "student",
                    "full_name": "Aarav Test",
                    "email": "aarav@stu.test",
                    "password": "StrongPassword123",
                    "phone": "9900112233",
                    "area": "Indiranagar",
                    "college": "St. Joseph's",
                    "desired_hours": "7 PM - 11 PM",
                },
            )
            assert r.status_code == 201, r.text
            stu1_csrf = r.json()["csrf_token"]

            # Student #2 MUST be blocked by atomic cap!
            r = stu2_client.post(
                "/api/auth/register",
                json={
                    "role": "student",
                    "full_name": "Second Student",
                    "email": "stu2@stu.test",
                    "password": "StrongPassword123",
                    "area": "Koramangala",
                },
            )
            assert r.status_code == 409
            assert r.json()["code"] == "CAP_REACHED"

            # Waitlist works + formula injection safe CSV
            r = stu2_client.post(
                "/api/waitlist",
                json={
                    "full_name": "=HYPERLINK(\"bad\")",
                    "email": "stu2@stu.test",
                    "phone": "9900990099",
                    "area": "Koramangala",
                    "fee_acknowledged": True,
                },
            )
            assert r.status_code == 201
            assert r.json()["position"] == 1
            csv_resp = admin_client.get("/api/admin/waitlist.csv")
            assert csv_resp.status_code == 200
            assert "'=HYPERLINK" in csv_resp.text

            # 6. Student #1 submits full 12-digit Aadhaar + EXIF photo → auto-masked & encrypted!
            jpeg_with_exif = _make_test_jpeg()
            assert b"SECRET_GPS_EXIF_MARKER" in jpeg_with_exif
            r = stu1_client.post(
                "/api/profile/verification",
                data={
                    "id_type": "masked_aadhaar",
                    "id_number": "2345 6789 0123",
                    "consent": "1",
                },
                files={"id_photo": ("aadhaar.jpg", jpeg_with_exif, "image/jpeg")},
                headers={"X-Sparkscrew-CSRF": stu1_csrf},
            )
            assert r.status_code == 200, r.text
            assert r.json()["auto_masked"] is True
            assert r.json()["user"]["id_masked"] == "XXXX XXXX 0123"
            assert r.json()["user"]["id_has_photo"] is True

            # Verify raw DB contains NO plaintext Aadhaar, phone, or EXIF string!
            raw_conn = sqlite3.connect(str(db_path))
            row = raw_conn.execute(
                "SELECT phone_enc, id_masked, id_photo_enc FROM users WHERE email = 'aarav@stu.test'"
            ).fetchone()
            raw_conn.close()
            assert "9900112233" not in (row[0] or "")
            assert row[0].startswith("enc:v1:")
            assert "0123" not in (row[1] or "")
            assert row[1].startswith("enc:v1:")
            assert b"SECRET_GPS_EXIF_MARKER" not in row[2]
            assert not row[2].startswith(b"\xff\xd8")  # encrypted, not raw JPEG

            raw_db_bytes = db_path.read_bytes()
            assert b"234567890123" not in raw_db_bytes
            assert b"2345 6789" not in raw_db_bytes
            assert b"SECRET_GPS_EXIF_MARKER" not in raw_db_bytes

            # 7. Student #1 applies with proposed pay (Student Decides)
            r = stu1_client.post(
                f"/api/jobs/{job_id}/apply",
                json={"proposed_pay_amount": 130, "proposed_pay_unit": "hourly", "note": "Can start tonight!"},
                headers={"X-Sparkscrew-CSRF": stu1_csrf},
            )
            assert r.status_code == 201, r.text
            app_id = r.json()["application_id"]

            # Employer #1 got a notification
            notifs = emp_client.get("/api/notifications").json()
            assert notifs["unread_count"] >= 1
            assert any("Evening Billing Helper" in n["title"] for n in notifs["notifications"])

            # Employer #2 MUST be blocked from viewing Employer #1's applicant ID photo!
            assert emp2_client.get(f"/api/applications/{app_id}/id-photo").status_code == 403

            # Employer #1 CAN decrypt & view ID photo (EXIF stripped!)
            photo_resp = emp_client.get(f"/api/applications/{app_id}/id-photo")
            assert photo_resp.status_code == 200
            assert photo_resp.content.startswith(b"\xff\xd8")
            assert b"SECRET_GPS_EXIF_MARKER" not in photo_resp.content

            # Employer #1 marks student ID verified in-person & purges stored photo!
            r = emp_client.patch(
                f"/api/applications/{app_id}",
                json={
                    "status": "verified",
                    "employer_message": "Verified in person! See you at 7 PM.",
                    "verify_id_in_person": True,
                    "purge_photo": True,
                },
                headers={"X-Sparkscrew-CSRF": emp_csrf},
            )
            assert r.status_code == 200

            # Photo is now permanently purged!
            assert emp_client.get(f"/api/applications/{app_id}/id-photo").status_code == 404

            # Student now sees employer's contact phone & notification!
            stu_apps = stu1_client.get("/api/student/applications").json()["applications"]
            assert stu_apps[0]["status"] == "verified"
            assert stu_apps[0]["employer_phone"] == "+91 98450 11223"

            # Audit log captured photo view + verification!
            logs = emp_client.get("/api/audit-logs").json()["logs"]
            actions = {l["action"] for l in logs}
            assert "view_id_photo" in actions
            assert "verify_id_in_person" in actions

            # 8. Admin raises cap → Student #2 can now register!
            r = admin_client.patch(
                "/api/admin/settings",
                json={"student_cap": 5},
                headers={"X-Sparkscrew-CSRF": admin_csrf},
            )
            assert r.status_code == 200
            r = stu2_client.post(
                "/api/auth/register",
                json={
                    "role": "student",
                    "full_name": "Second Student",
                    "email": "stu2@stu.test",
                    "password": "StrongPassword123",
                    "area": "Koramangala",
                },
            )
            assert r.status_code == 201

            # 9. DPDP Right to Erasure
            r = stu1_client.delete(
                "/api/profile/verification", headers={"X-Sparkscrew-CSRF": stu1_csrf}
            )
            assert r.status_code == 200
            assert r.json()["user"]["id_status"] == "purged"
            assert r.json()["user"]["id_masked"] == ""

            print("ALL SPARKSCREW END-TO-END SECURITY & FEATURE TESTS PASSED!")


if __name__ == "__main__":
    test_field_cipher_aad_and_tamper()
    test_end_to_end_flows()
