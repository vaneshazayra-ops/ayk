# Spesifikasi Request

```
Method: POST
URL: https://loop-lite.esb.co.id/api/web/app/reinstatement/process
```

## Header

```
Content-Type: application/json
Accept: application/json, text/plain, */*
Authorization: Bearer <LOOP_TOKEN>
DataGroup-Code: AYAMKEPRABON
Sec-Fetch-Site: cross-site
Sec-Fetch-Mode: cors
Origin: https://lite.esbloop.co.id
User-Agent: Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.3 Mobile/15E148 Safari/604.1
Referer: https://lite.esbloop.co.id/
Sec-Fetch-Dest: empty
Accept-Language: en-GB,en-US;q=0.9,en;q=0.8
Priority: u=3, i
```

## Body

```json
{
  "salesNo": "<sales number, diacak>"
}
```

## Contoh respons

| salesNo | Hasil |
|---|---|
| `SAKELK019670756051` | Sales already claimed (CLAIMED) |
| `SAKELK019670756053` | Sales Number is not eligible for reinstatement (INVALID) |
| `SAKTU178807535795` | Failed to process reinstatement. The sales/bill number cannot be reinstated more than 7 days after the transaction. (EXPIRED) |

## Perilaku yang diharapkan

- POST berulang dengan `salesNo` acak.
- Jeda 5 detik setiap kali POST.
- Loop sampai jumlah percobaan yang diinginkan tercapai.
