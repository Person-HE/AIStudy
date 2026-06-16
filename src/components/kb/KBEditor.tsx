import React, { useRef, useEffect } from 'react';
import { Editor, Viewer } from '@toast-ui/react-editor';
import '@toast-ui/editor/dist/toastui-editor.css';
import '@toast-ui/editor/dist/i18n/zh-cn';

interface KBEditorProps {
  nodeId: string;
  initialValue: string;
  onChange: (value: string) => void;
  isEditing: boolean;
}

export const KBEditor: React.FC<KBEditorProps> = ({ nodeId, initialValue, onChange, isEditing }) => {
  const editorRef = useRef<Editor>(null);

  useEffect(() => {
    if (isEditing && editorRef.current) {
      const instance = editorRef.current.getInstance();
      if (instance.getMarkdown() !== initialValue) {
        instance.setMarkdown(initialValue);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodeId, isEditing, initialValue]); // Added initialValue to dependencies so it updates after async fetch

  return (
    <div className="h-full w-full overflow-hidden">
      {isEditing ? (
        <Editor
          key={`editor-${nodeId}`}
          ref={editorRef}
          initialValue={initialValue}
          previewStyle="vertical"
          height="100%"
          initialEditType="wysiwyg"
          useCommandShortcut={true}
          language="zh-CN"
          hideModeSwitch={true}
          onChange={() => {
            if (editorRef.current) {
              onChange(editorRef.current.getInstance().getMarkdown());
            }
          }}
        />
      ) : (
        <div className="h-full overflow-y-auto p-6 custom-scrollbar">
          <div className="max-w-4xl mx-auto">
            <Viewer key={`viewer-${nodeId}-${initialValue.length}`} initialValue={initialValue} />
          </div>
        </div>
      )}
    </div>
  );
};
