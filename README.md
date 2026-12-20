**Agentic demo app for basic interactivity between agents and human approver**
- Activate the virtual environment first (.venv).
- Run server using,
```
uvicorn app.main:app --reload
```

- The front end needs to on `http://localhost:5173` for the current CORS setup.

</br>

- Run py tests using,
```
pytest -v
```

---

- In the front end for playwright,
```
npx playwright test --headed
```
